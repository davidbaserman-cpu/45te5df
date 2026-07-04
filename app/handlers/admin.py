"""Админ-панель внутри бота (/admin). Доступ по whitelist ID из .env."""
from __future__ import annotations

import asyncio
from decimal import Decimal, InvalidOperation

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.models import BroadcastFilter, User
from app.db.repositories import (
    AdminLogRepo,
    ChannelRepo,
    PaymentRepo,
    SubscriptionRepo,
    TariffRepo,
    TextRepo,
    UserRepo,
)
from app.keyboards.admin import (
    admin_menu,
    back_to_admin,
    broadcast_confirm_keyboard,
    broadcast_filter_keyboard,
    channels_admin_keyboard,
    tariffs_admin_keyboard,
    text_editor_keyboard,
    texts_admin_keyboard,
)
from app.logger import get_logger
from app.services.stats import collect_stats
from app.texts_default import DEFAULT_TEXTS
from app.states import AdminBroadcast, AdminChannel, AdminTariff, AdminText, AdminUserSearch

router = Router(name="admin")
log = get_logger("handlers.admin")


def _is_admin(user: User | None, tg_id: int) -> bool:
    return settings.is_admin(tg_id) or bool(user and user.is_admin)


@router.message(Command("admin"))
@router.message(F.text == "⚙️ Админ-панель")
async def open_admin(message: Message, user: User) -> None:
    if not _is_admin(user, message.from_user.id):
        return
    await message.answer("⚙️ <b>Админ-панель</b>", reply_markup=admin_menu())


@router.callback_query(F.data == "admin:menu")
async def cb_admin_menu(call: CallbackQuery, user: User, state: FSMContext) -> None:
    if not _is_admin(user, call.from_user.id):
        await call.answer()
        return
    await state.clear()
    await call.message.edit_text("⚙️ <b>Админ-панель</b>", reply_markup=admin_menu())
    await call.answer()


# --------------------------- Статистика ---------------------------
def _stats_text(s, cur: str) -> str:
    return (
        "📊 <b>Статистика</b>\n"
        "───────────────────\n"
        "👥 <b>Пользователи</b>\n"
        f"• Всего: <b>{s.total_users}</b>\n"
        f"• Новых за сутки: <b>{s.new_users_today}</b>\n"
        f"• Забанено: <b>{s.banned_users}</b>\n\n"
        "📦 <b>Подписки и магазины</b>\n"
        f"• Активных подписок: <b>{s.active_subscriptions}</b>\n"
        f"• Привязано магазинов: <b>{s.bound_stores}</b>\n\n"
        "💰 <b>Доход</b>\n"
        f"• За день: <b>{s.revenue_today:g} {cur}</b>\n"
        f"• За неделю: <b>{s.revenue_week:g} {cur}</b>\n"
        f"• За месяц: <b>{s.revenue_month:g} {cur}</b>"
    )


@router.message(Command("stats"))
async def cmd_stats(message: Message, user: User, session: AsyncSession) -> None:
    if not _is_admin(user, message.from_user.id):
        return
    s = await collect_stats(session)
    await message.answer(
        _stats_text(s, settings.default_currency), reply_markup=back_to_admin()
    )


@router.callback_query(F.data == "admin:stats")
async def cb_stats(call: CallbackQuery, user: User, session: AsyncSession) -> None:
    if not _is_admin(user, call.from_user.id):
        await call.answer()
        return
    s = await collect_stats(session)
    await call.message.edit_text(
        _stats_text(s, settings.default_currency), reply_markup=back_to_admin()
    )
    await call.answer()


# --------------------------- Тарифы ---------------------------
@router.callback_query(F.data == "admin:tariffs")
async def cb_tariffs(call: CallbackQuery, user: User, session: AsyncSession) -> None:
    if not _is_admin(user, call.from_user.id):
        await call.answer()
        return
    tariffs = await TariffRepo(session).list_all()
    await call.message.edit_text(
        "💰 <b>Тарифы</b>\nНажмите на тариф, чтобы вкл/выкл.",
        reply_markup=tariffs_admin_keyboard(tariffs),
    )
    await call.answer()


@router.callback_query(F.data.startswith("admin:tariff_toggle:"))
async def cb_tariff_toggle(call: CallbackQuery, user: User, session: AsyncSession) -> None:
    if not _is_admin(user, call.from_user.id):
        await call.answer()
        return
    tariff_id = int(call.data.rsplit(":", 1)[1])
    repo = TariffRepo(session)
    tariff = await repo.get(tariff_id)
    if tariff:
        await repo.set_active(tariff, not tariff.is_active)
        await AdminLogRepo(session).log(
            call.from_user.id, "tariff_toggle", comment=f"tariff={tariff_id} active={tariff.is_active}"
        )
    tariffs = await repo.list_all()
    await call.message.edit_reply_markup(reply_markup=tariffs_admin_keyboard(tariffs))
    await call.answer("Обновлено")


@router.callback_query(F.data == "admin:tariff_add")
async def cb_tariff_add(call: CallbackQuery, user: User, state: FSMContext) -> None:
    if not _is_admin(user, call.from_user.id):
        await call.answer()
        return
    await state.set_state(AdminTariff.title)
    await call.message.answer("Введите название тарифа (напр. «📆 1 месяц»):")
    await call.answer()


@router.message(AdminTariff.title)
async def tariff_title(message: Message, state: FSMContext) -> None:
    await state.update_data(title=message.text.strip())
    await state.set_state(AdminTariff.duration)
    await message.answer("Срок действия в днях (целое число):")


@router.message(AdminTariff.duration)
async def tariff_duration(message: Message, state: FSMContext) -> None:
    try:
        days = int(message.text.strip())
        if days <= 0:
            raise ValueError
    except ValueError:
        await message.answer("Нужно положительное целое число. Попробуйте ещё раз:")
        return
    await state.update_data(duration=days)
    await state.set_state(AdminTariff.price)
    await message.answer("Цена (напр. 899):")


@router.message(AdminTariff.price)
async def tariff_price(message: Message, state: FSMContext, session: AsyncSession) -> None:
    try:
        price = Decimal(message.text.strip().replace(",", "."))
        if price < 0:
            raise InvalidOperation
    except InvalidOperation:
        await message.answer("Нужно число. Попробуйте ещё раз:")
        return
    data = await state.get_data()
    await TariffRepo(session).create(
        title=data["title"],
        duration_days=data["duration"],
        price=price,
        currency=settings.default_currency,
    )
    await AdminLogRepo(session).log(message.from_user.id, "tariff_add", comment=data["title"])
    await state.clear()
    await message.answer("✅ Тариф добавлен.", reply_markup=admin_menu())


# --------------------------- Каналы ---------------------------
@router.callback_query(F.data == "admin:channels")
async def cb_channels(call: CallbackQuery, user: User, session: AsyncSession) -> None:
    if not _is_admin(user, call.from_user.id):
        await call.answer()
        return
    channels = await ChannelRepo(session).list_all()
    await call.message.edit_text(
        "📢 <b>Обязательные каналы</b>",
        reply_markup=channels_admin_keyboard(channels),
    )
    await call.answer()


@router.callback_query(F.data.startswith("admin:channel_del:"))
async def cb_channel_del(call: CallbackQuery, user: User, session: AsyncSession) -> None:
    if not _is_admin(user, call.from_user.id):
        await call.answer()
        return
    channel_id = int(call.data.rsplit(":", 1)[1])
    repo = ChannelRepo(session)
    channel = await repo.get(channel_id)
    if channel:
        await repo.delete(channel)
        await AdminLogRepo(session).log(call.from_user.id, "channel_del", comment=str(channel_id))
    channels = await repo.list_all()
    await call.message.edit_reply_markup(reply_markup=channels_admin_keyboard(channels))
    await call.answer("Удалено")


@router.callback_query(F.data == "admin:channel_add")
async def cb_channel_add(call: CallbackQuery, user: User, state: FSMContext) -> None:
    if not _is_admin(user, call.from_user.id):
        await call.answer()
        return
    await state.set_state(AdminChannel.chat_id)
    await call.message.answer(
        "Введите chat_id канала (напр. -1001234567890).\n"
        "Бот должен быть администратором этого канала."
    )
    await call.answer()


@router.message(AdminChannel.chat_id)
async def channel_chat_id(message: Message, state: FSMContext) -> None:
    try:
        chat_id = int(message.text.strip())
    except ValueError:
        await message.answer("chat_id — это число. Попробуйте ещё раз:")
        return
    await state.update_data(chat_id=chat_id)
    await state.set_state(AdminChannel.link)
    await message.answer("Ссылка или @username канала:")


@router.message(AdminChannel.link)
async def channel_link(message: Message, state: FSMContext) -> None:
    await state.update_data(link=message.text.strip())
    await state.set_state(AdminChannel.title)
    await message.answer("Название канала (для кнопки):")


@router.message(AdminChannel.title)
async def channel_title(message: Message, state: FSMContext, session: AsyncSession) -> None:
    data = await state.get_data()
    await ChannelRepo(session).add(
        chat_id=data["chat_id"],
        username_or_link=data["link"],
        title=message.text.strip(),
    )
    await AdminLogRepo(session).log(message.from_user.id, "channel_add", comment=data["link"])
    await state.clear()
    await message.answer("✅ Канал добавлен.", reply_markup=admin_menu())


# --------------------------- Поиск пользователей ---------------------------
@router.callback_query(F.data == "admin:users")
async def cb_users(call: CallbackQuery, user: User, state: FSMContext) -> None:
    if not _is_admin(user, call.from_user.id):
        await call.answer()
        return
    await state.set_state(AdminUserSearch.query)
    await call.message.answer("Введите tg_id или @username пользователя для поиска:")
    await call.answer()


@router.message(AdminUserSearch.query)
async def users_search(message: Message, state: FSMContext, session: AsyncSession) -> None:
    await state.clear()
    query = message.text.strip().lstrip("@")
    users = UserRepo(session)
    target: User | None = None
    if query.isdigit():
        target = await users.get_by_tg_id(int(query))
    if target is None:
        from sqlalchemy import select

        res = await session.execute(select(User).where(User.username == query))
        target = res.scalar_one_or_none()
    if target is None:
        await message.answer("Пользователь не найден.", reply_markup=admin_menu())
        return
    subs = SubscriptionRepo(session)
    active = await subs.get_active(target.id)
    status = "✅ активна" if active else "❌ нет"
    end = active.end_at.strftime("%d.%m.%Y %H:%M") if active and active.end_at else "-"
    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="➕ +30 дней", callback_data=f"admin:grant:{target.id}:30"
                ),
                InlineKeyboardButton(
                    text="➕ +7 дней", callback_data=f"admin:grant:{target.id}:7"
                ),
            ],
            [
                InlineKeyboardButton(
                    text="🚫 Отозвать", callback_data=f"admin:revoke:{target.id}"
                ),
                InlineKeyboardButton(
                    text=("✅ Разбанить" if target.is_banned else "⛔ Забанить"),
                    callback_data=f"admin:ban:{target.id}",
                ),
            ],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="admin:menu")],
        ]
    )
    await message.answer(
        f"👤 <b>Пользователь</b>\n"
        f"tg_id: <code>{target.tg_id}</code>\n"
        f"username: @{target.username or '-'}\n"
        f"Подписка: {status} (до {end})\n"
        f"Бан: {'да' if target.is_banned else 'нет'}",
        reply_markup=kb,
    )


@router.callback_query(F.data.startswith("admin:grant:"))
async def cb_grant(call: CallbackQuery, user: User, session: AsyncSession) -> None:
    if not _is_admin(user, call.from_user.id):
        await call.answer()
        return
    _, _, uid, days = call.data.split(":")
    subs = SubscriptionRepo(session)
    await subs.grant_or_extend(user_id=int(uid), tariff_id=None, duration_days=int(days))
    await AdminLogRepo(session).log(
        call.from_user.id, "grant", target_user_id=int(uid), comment=f"+{days}d"
    )
    await call.answer(f"Выдано +{days} дней", show_alert=True)


@router.callback_query(F.data.startswith("admin:revoke:"))
async def cb_revoke(call: CallbackQuery, user: User, session: AsyncSession) -> None:
    if not _is_admin(user, call.from_user.id):
        await call.answer()
        return
    uid = int(call.data.rsplit(":", 1)[1])
    subs = SubscriptionRepo(session)
    active = await subs.get_active(uid)
    if active:
        await subs.revoke(active)
        await AdminLogRepo(session).log(call.from_user.id, "revoke", target_user_id=uid)
        await call.answer("Подписка отозвана", show_alert=True)
    else:
        await call.answer("Нет активной подписки", show_alert=True)


@router.callback_query(F.data.startswith("admin:ban:"))
async def cb_ban(call: CallbackQuery, user: User, session: AsyncSession) -> None:
    if not _is_admin(user, call.from_user.id):
        await call.answer()
        return
    uid = int(call.data.rsplit(":", 1)[1])
    users = UserRepo(session)
    target = await users.get_by_id(uid)
    if target:
        await users.set_banned(target, not target.is_banned)
        await AdminLogRepo(session).log(
            call.from_user.id, "ban_toggle", target_user_id=uid, comment=str(target.is_banned)
        )
        await call.answer("Готово", show_alert=True)
    else:
        await call.answer("Не найден", show_alert=True)


# --------------------------- Редактирование текстов ---------------------------
@router.callback_query(F.data == "admin:texts")
async def cb_texts(call: CallbackQuery, user: User, session: AsyncSession) -> None:
    if not _is_admin(user, call.from_user.id):
        await call.answer()
        return
    texts = await TextRepo(session).all()
    await call.message.edit_text(
        "📄 <b>Редактирование текстов</b>\nВыберите ключ:",
        reply_markup=texts_admin_keyboard(sorted(texts.keys())),
    )
    await call.answer()


def _text_editor_view(key: str, current: str) -> str:
    body = current if current.strip() else "<i>(пусто)</i>"
    return (
        "📝 <b>Редактор текста</b>\n"
        f"Ключ: <code>{key}</code>\n"
        "───────────────────\n"
        "<b>Текущий текст:</b>\n\n"
        f"{body}\n\n"
        "ℹ️ Можно использовать HTML-разметку (&lt;b&gt;, &lt;i&gt;, &lt;a&gt;) "
        "и переменные в фигурных скобках, если они есть в шаблоне."
    )


@router.callback_query(F.data.startswith("admin:text_edit:"))
async def cb_text_edit(call: CallbackQuery, user: User, state: FSMContext, session: AsyncSession) -> None:
    if not _is_admin(user, call.from_user.id):
        await call.answer()
        return
    await state.clear()
    key = call.data.split(":", 2)[2]
    current = await TextRepo(session).get(key)
    try:
        await call.message.edit_text(
            _text_editor_view(key, current), reply_markup=text_editor_keyboard(key)
        )
    except Exception:  # noqa: BLE001
        await call.message.answer(
            _text_editor_view(key, current), reply_markup=text_editor_keyboard(key)
        )
    await call.answer()


@router.callback_query(F.data.startswith("admin:text_write:"))
async def cb_text_write(call: CallbackQuery, user: User, state: FSMContext) -> None:
    if not _is_admin(user, call.from_user.id):
        await call.answer()
        return
    key = call.data.split(":", 2)[2]
    await state.set_state(AdminText.waiting_value)
    await state.update_data(text_key=key)
    await call.message.answer(
        f"✉️ Отправьте новый текст для «<code>{key}</code>» одним сообщением."
    )
    await call.answer()


@router.callback_query(F.data.startswith("admin:text_reset:"))
async def cb_text_reset(call: CallbackQuery, user: User, state: FSMContext, session: AsyncSession) -> None:
    if not _is_admin(user, call.from_user.id):
        await call.answer()
        return
    await state.clear()
    key = call.data.split(":", 2)[2]
    default = DEFAULT_TEXTS.get(key)
    if default is None:
        await call.answer("Для этого ключа нет стандартного значения", show_alert=True)
        return
    await TextRepo(session).set(key, default)
    await AdminLogRepo(session).log(call.from_user.id, "text_reset", comment=key)
    try:
        await call.message.edit_text(
            _text_editor_view(key, default), reply_markup=text_editor_keyboard(key)
        )
    except Exception:  # noqa: BLE001
        pass
    await call.answer("Сброшено к стандартному", show_alert=True)


@router.message(AdminText.waiting_value)
async def text_save(message: Message, state: FSMContext, session: AsyncSession) -> None:
    data = await state.get_data()
    key = data.get("text_key")
    if not key:
        await state.clear()
        return
    new_value = message.html_text or message.text or ""
    await TextRepo(session).set(key, new_value)
    await AdminLogRepo(session).log(message.from_user.id, "text_edit", comment=key)
    await state.clear()
    await message.answer(
        "✅ Текст обновлён.\n\n" + _text_editor_view(key, new_value),
        reply_markup=text_editor_keyboard(key),
    )


# --------------------------- Рассылка ---------------------------
@router.callback_query(F.data == "admin:broadcast")
async def cb_broadcast(call: CallbackQuery, user: User, state: FSMContext) -> None:
    if not _is_admin(user, call.from_user.id):
        await call.answer()
        return
    await state.clear()
    await call.message.edit_text(
        "📣 <b>Рассылка</b>\nВыберите аудиторию:",
        reply_markup=broadcast_filter_keyboard(),
    )
    await call.answer()


@router.callback_query(F.data.startswith("admin:bc_filter:"))
async def cb_bc_filter(call: CallbackQuery, user: User, state: FSMContext) -> None:
    if not _is_admin(user, call.from_user.id):
        await call.answer()
        return
    flt = call.data.rsplit(":", 1)[1]
    labels = {"all": "всем", "active": "активным", "expired": "истёкшим"}
    await state.set_state(AdminBroadcast.text)
    await state.update_data(bc_filter=flt)
    await call.message.answer(
        f"📣 <b>Рассылка → {labels.get(flt, flt)}</b>\n\n"
        "Отправьте сообщение для рассылки.\n"
        "Можно отправить текст, 🖼 фото, 🎥 видео, GIF или сообщение с кнопками — "
        "оно будет доставлено в исходном виде."
    )
    await call.answer()


@router.message(AdminBroadcast.text)
async def bc_text(message: Message, state: FSMContext, bot: Bot, session: AsyncSession) -> None:
    data = await state.get_data()
    flt = data.get("bc_filter", "all")
    recipients = await _recipients(session, flt)
    await state.update_data(
        bc_from_chat=message.chat.id, bc_msg_id=message.message_id, bc_count=len(recipients)
    )
    await state.set_state(AdminBroadcast.confirm)
    # Предпросмотр — точная копия будущего сообщения.
    try:
        await bot.copy_message(
            chat_id=message.chat.id,
            from_chat_id=message.chat.id,
            message_id=message.message_id,
        )
    except Exception:  # noqa: BLE001
        pass
    await message.answer(
        f"👆 Так будет выглядеть рассылка.\n\n"
        f"👥 Получателей: <b>{len(recipients)}</b>\n\nОтправить?",
        reply_markup=broadcast_confirm_keyboard(),
    )


@router.callback_query(F.data == "admin:bc_send", AdminBroadcast.confirm)
async def cb_bc_send(
    call: CallbackQuery, user: User, state: FSMContext, bot: Bot, session: AsyncSession
) -> None:
    if not _is_admin(user, call.from_user.id):
        await call.answer()
        return
    data = await state.get_data()
    await state.clear()
    flt = data.get("bc_filter", "all")
    from_chat = data.get("bc_from_chat")
    msg_id = data.get("bc_msg_id")
    if from_chat is None or msg_id is None:
        await call.answer("Сообщение для рассылки не найдено", show_alert=True)
        return
    await call.message.edit_text("📣 Рассылка запущена…")
    await call.answer()

    tg_ids = await _recipients(session, flt)
    sent = failed = 0
    users = UserRepo(session)
    for tg_id, uid in tg_ids:
        try:
            await bot.copy_message(
                chat_id=tg_id, from_chat_id=from_chat, message_id=msg_id
            )
            sent += 1
        except Exception:  # noqa: BLE001  — заблокировал бота и т.п.
            failed += 1
            await users.mark_blocked(uid, True)
        # Мягкий троттлинг, чтобы не ловить flood-лимиты Telegram.
        await asyncio.sleep(0.05)
    await AdminLogRepo(session).log(
        call.from_user.id, "broadcast", comment=f"filter={flt} sent={sent} failed={failed}"
    )
    await bot.send_message(
        call.from_user.id,
        "✅ <b>Рассылка завершена</b>\n"
        f"📨 Отправлено: <b>{sent}</b>\n"
        f"⚠️ Ошибок: <b>{failed}</b>",
        reply_markup=admin_menu(),
    )


async def _recipients(session: AsyncSession, flt: str) -> list[tuple[int, int]]:
    from sqlalchemy import select

    subs = SubscriptionRepo(session)
    stmt = select(User.tg_id, User.id).where(User.is_blocked_bot.is_(False))
    res = await session.execute(stmt)
    all_rows = [(row[0], row[1]) for row in res.all()]
    if flt == "all":
        return all_rows
    active_ids = set(await subs.active_user_ids())
    if flt == "active":
        return [(tg, uid) for tg, uid in all_rows if uid in active_ids]
    # expired: все, кто не активен
    return [(tg, uid) for tg, uid in all_rows if uid not in active_ids]


# --------------------------- Экспорт платежей ---------------------------
@router.callback_query(F.data == "admin:export")
async def cb_export(call: CallbackQuery, user: User, bot: Bot, session: AsyncSession) -> None:
    if not _is_admin(user, call.from_user.id):
        await call.answer()
        return
    import csv
    import io

    payments = await PaymentRepo(session).all_paid()
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["id", "user_id", "amount", "currency", "platega_payment_id", "paid_at"])
    for p in payments:
        writer.writerow(
            [
                p.id,
                p.user_id,
                f"{p.amount:g}",
                p.currency,
                p.platega_payment_id or "",
                p.paid_at.isoformat() if p.paid_at else "",
            ]
        )
    data = buffer.getvalue().encode("utf-8-sig")
    file = BufferedInputFile(data, filename="payments.csv")
    await bot.send_document(call.from_user.id, file, caption="🧾 Экспорт оплаченных платежей")
    await call.answer("Готово")


@router.callback_query(F.data == "noop")
async def cb_noop(call: CallbackQuery) -> None:
    await call.answer()
