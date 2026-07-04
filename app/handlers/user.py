"""Пользовательские хендлеры: /start, меню, личный кабинет, документы, поддержка."""
from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.models import User
from app.db.repositories import (
    ChannelRepo,
    PaymentRepo,
    SubscriptionRepo,
    TariffRepo,
    TextRepo,
)
from app.keyboards.user import (
    channels_keyboard,
    documents_keyboard,
    main_menu,
    renew_keyboard,
    support_keyboard,
    tariffs_keyboard,
)
from app.services.channels import get_missing_channels

router = Router(name="user")


async def _show_main_menu(message: Message, user: User, session: AsyncSession) -> None:
    texts = TextRepo(session)
    # Опциональный приветственный стикер (можно премиум) — если задан file_id.
    if settings.welcome_sticker_id:
        try:
            await message.answer_sticker(settings.welcome_sticker_id)
        except Exception:  # noqa: BLE001  — неверный file_id не должен ломать /start
            pass
    await message.answer(
        await texts.get("welcome"),
        reply_markup=main_menu(is_admin=user.is_admin),
    )


async def _require_channels(
    message: Message, bot: Bot, session: AsyncSession
) -> bool:
    """Возвращает True, если проверка пройдена (или каналов нет)."""
    channels = await ChannelRepo(session).list_active()
    if not channels:
        return True
    missing = await get_missing_channels(bot, message.from_user.id, channels)
    if not missing:
        return True
    texts = TextRepo(session)
    await message.answer(
        await texts.get("subscribe_required"),
        reply_markup=channels_keyboard(missing),
    )
    return False


@router.message(CommandStart())
@router.message(Command("menu"))
async def cmd_start(message: Message, bot: Bot, user: User, session: AsyncSession) -> None:
    if user.is_banned:
        await message.answer("⛔ Вы заблокированы.")
        return
    if await _require_channels(message, bot, session):
        await _show_main_menu(message, user, session)


@router.callback_query(F.data == "check_subscription")
async def cb_check_subscription(
    call: CallbackQuery, bot: Bot, user: User, session: AsyncSession
) -> None:
    channels = await ChannelRepo(session).list_active()
    missing = await get_missing_channels(bot, call.from_user.id, channels)
    if missing:
        titles = ", ".join(ch.title for ch in missing)
        await call.answer(f"Пока не хватает: {titles}", show_alert=True)
        try:
            await call.message.edit_reply_markup(reply_markup=channels_keyboard(missing))
        except Exception:  # noqa: BLE001
            pass
        return
    await call.answer("Готово! Доступ открыт ✅", show_alert=False)
    try:
        await call.message.delete()
    except Exception:  # noqa: BLE001
        pass
    await _show_main_menu(call.message, user, session)


@router.message(Command("cabinet"))
@router.message(F.text == "👤 Личный кабинет")
async def personal_cabinet(message: Message, user: User, session: AsyncSession) -> None:
    subs = SubscriptionRepo(session)
    payments = PaymentRepo(session)
    active = await subs.get_active(user.id)
    lines = ["👤 <b>Личный кабинет</b>", "───────────────────"]
    if active and active.end_at:
        end = active.end_at.strftime("%d.%m.%Y %H:%M")
        tariff_title = active.tariff.title if active.tariff else "—"
        lines.append("🟢 Статус подписки: <b>активна</b>")
        lines.append(f"🏷 Тариф: <b>{tariff_title}</b>")
        lines.append(f"📅 Действует до: <b>{end}</b>")
    else:
        lines.append("🔴 Статус подписки: <b>неактивна</b>")
        lines.append("ℹ️ Оформите подписку через «💳 Купить подписку».")
    history = await payments.last_for_user(user.id, limit=5)
    if history:
        lines.append("")
        lines.append("🧾 <b>Последние платежи:</b>")
        for p in history:
            date = p.created_at.strftime("%d.%m.%Y")
            lines.append(f"• {date} — {p.amount:g} {p.currency} — {p.status.value}")
    await message.answer("\n".join(lines), reply_markup=renew_keyboard())


@router.message(Command("buy"))
@router.message(F.text == "💰 Тарифы")
@router.message(F.text == "💳 Купить подписку")
async def show_tariffs(message: Message, session: AsyncSession) -> None:
    tariffs = await TariffRepo(session).list_active()
    if not tariffs:
        await message.answer("⏳ Пока нет доступных тарифов. Загляните позже.")
        return
    await message.answer(
        "💰 <b>Тарифы</b>\nВыберите подходящий вариант подписки:",
        reply_markup=tariffs_keyboard(tariffs),
    )


@router.callback_query(F.data == "open_tariffs")
async def cb_open_tariffs(call: CallbackQuery, session: AsyncSession) -> None:
    tariffs = await TariffRepo(session).list_active()
    if not tariffs:
        await call.answer("Нет доступных тарифов", show_alert=True)
        return
    await call.message.answer(
        "💰 <b>Тарифы</b>\nВыберите подходящий вариант подписки:",
        reply_markup=tariffs_keyboard(tariffs),
    )
    await call.answer()


@router.message(Command("docs"))
@router.message(F.text == "📄 Документы")
async def show_documents(message: Message, session: AsyncSession) -> None:
    """Одна кнопка меню → сообщение с двумя ссылками-кнопками."""
    intro = await TextRepo(session).get("documents_intro")
    await message.answer(
        intro,
        reply_markup=documents_keyboard(
            offer_url=settings.offer_url,
            privacy_url=settings.privacy_url,
        ),
        disable_web_page_preview=True,
    )


@router.message(Command("support"))
@router.message(F.text == "🆘 Поддержка")
async def show_support(message: Message, session: AsyncSession) -> None:
    """Поддержка — прямая ссылка на оператора."""
    text = await TextRepo(session).get("support")
    await message.answer(
        text,
        reply_markup=support_keyboard(settings.support_url),
        disable_web_page_preview=True,
    )
