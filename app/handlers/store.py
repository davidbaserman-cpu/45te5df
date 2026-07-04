"""Привязка магазина YooMarket и работа с ним — целиком внутри Telegram.

Логика:
1. После успешной оплаты подписки пользователь привязывает свой магазин:
   бот через FSM запрашивает API-ключ продавца, проверяет его через /check
   и сохраняет в БД, привязывая к telegram_id.
2. После привязки открывается меню работы с магазином (заказы, лоты, инфо).
"""
from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import User
from app.db.repositories import StoreRepo, SubscriptionRepo, TextRepo
from app.keyboards.store import (
    bind_cancel_keyboard,
    order_card_keyboard,
    orders_keyboard,
    store_back_menu,
    store_menu,
)
from app.logger import get_logger
from app.services.yoomarket import YooMarketAPI, YooMarketAuthError, YooMarketError
from app.states import StoreBind

router = Router(name="store")
log = get_logger("handlers.store")


# --------------------------------------------------------------------- helpers
async def _has_active_sub(user: User, session: AsyncSession) -> bool:
    return await SubscriptionRepo(session).get_active(user.id) is not None


async def _get_api(user: User, session: AsyncSession):
    store = await StoreRepo(session).get_by_user(user.id)
    if store is None:
        return None, None
    return YooMarketAPI(api_key=store.api_key, base_url=store.base_url), store


async def _start_binding(message: Message, session: AsyncSession, state: FSMContext) -> None:
    await state.set_state(StoreBind.waiting_api_key)
    prompt = await TextRepo(session).get("store_bind_prompt")
    await message.answer(prompt, reply_markup=bind_cancel_keyboard())


async def open_store_entry(
    message: Message, user: User, session: AsyncSession, state: FSMContext
) -> None:
    """Единая точка входа в раздел магазина."""
    if not await _has_active_sub(user, session):
        await message.answer(await TextRepo(session).get("store_need_subscription"))
        return
    store = await StoreRepo(session).get_by_user(user.id)
    if store is None:
        await _start_binding(message, session, state)
        return
    await message.answer(
        f"🏪 <b>{store.shop_title or 'Ваш магазин'}</b>\nВыберите раздел:",
        reply_markup=store_menu(),
    )


# ------------------------------------------------------------------- binding
@router.message(Command("shop"))
@router.message(F.text == "🏪 Мой магазин")
async def btn_my_store(
    message: Message, user: User, session: AsyncSession, state: FSMContext
) -> None:
    await open_store_entry(message, user, session, state)


@router.callback_query(F.data == "store:bind_start")
async def cb_bind_start(
    call: CallbackQuery, user: User, session: AsyncSession, state: FSMContext
) -> None:
    if not await _has_active_sub(user, session):
        await call.answer("Нужна активная подписка", show_alert=True)
        return
    await call.answer()
    await _start_binding(call.message, session, state)


@router.callback_query(F.data == "store:bind_cancel")
async def cb_bind_cancel(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await call.answer("Отменено")
    try:
        await call.message.edit_reply_markup(reply_markup=None)
    except Exception:  # noqa: BLE001
        pass


@router.message(StoreBind.waiting_api_key, F.text)
async def process_api_key(
    message: Message, user: User, session: AsyncSession, state: FSMContext
) -> None:
    api_key = (message.text or "").strip()
    # Удаляем сообщение с ключом ради безопасности.
    try:
        await message.delete()
    except Exception:  # noqa: BLE001
        pass
    texts = TextRepo(session)
    if len(api_key) < 8:
        await message.answer(await texts.get("store_bind_invalid"), reply_markup=bind_cancel_keyboard())
        return
    api = YooMarketAPI(api_key=api_key)
    try:
        shop = await api.check()
    except YooMarketAuthError:
        await message.answer(await texts.get("store_bind_invalid"), reply_markup=bind_cancel_keyboard())
        return
    except YooMarketError as exc:
        await message.answer(
            "⚠️ Не удалось проверить ключ: " + exc.message,
            reply_markup=bind_cancel_keyboard(),
        )
        return
    await StoreRepo(session).upsert(
        user_id=user.id,
        api_key=api_key,
        base_url=api.base_url,
        shop_id=shop.id or None,
        shop_title=shop.title or None,
    )
    await state.clear()
    success = await texts.get("store_bind_success")
    await message.answer(success.format(shop=shop.title or "—"), reply_markup=store_menu())


# --------------------------------------------------------------- store menus
@router.callback_query(F.data == "store:menu")
async def cb_store_menu(call: CallbackQuery, user: User, session: AsyncSession) -> None:
    store = await StoreRepo(session).get_by_user(user.id)
    if store is None:
        await call.answer("Магазин не привязан", show_alert=True)
        return
    await call.answer()
    try:
        await call.message.edit_text(
            f"🏪 <b>{store.shop_title or 'Ваш магазин'}</b>\nВыберите раздел:",
            reply_markup=store_menu(),
        )
    except Exception:  # noqa: BLE001
        await call.message.answer(
            f"🏪 <b>{store.shop_title or 'Ваш магазин'}</b>\nВыберите раздел:",
            reply_markup=store_menu(),
        )


@router.callback_query(F.data == "store:info")
async def cb_store_info(call: CallbackQuery, user: User, session: AsyncSession) -> None:
    api, _ = await _get_api(user, session)
    if api is None:
        await call.answer("Магазин не привязан", show_alert=True)
        return
    await call.answer()
    try:
        shop = await api.check()
    except YooMarketError as exc:
        await call.message.answer("⚠️ " + exc.message)
        return
    await call.message.edit_text(
        f"ℹ️ <b>Магазин</b>\nID: <code>{shop.id}</code>\nНазвание: <b>{shop.title}</b>",
        reply_markup=store_back_menu(),
    )


@router.callback_query(F.data == "store:orders")
async def cb_store_orders(call: CallbackQuery, user: User, session: AsyncSession) -> None:
    api, _ = await _get_api(user, session)
    if api is None:
        await call.answer("Магазин не привязан", show_alert=True)
        return
    await call.answer()
    try:
        page = await api.get_orders()
    except YooMarketError as exc:
        await call.message.answer("⚠️ " + exc.message)
        return
    if not page.items:
        await call.message.edit_text("🧾 Заказов пока нет.", reply_markup=store_back_menu())
        return
    await call.message.edit_text(
        "🧾 <b>Последние заказы:</b>", reply_markup=orders_keyboard(page.items[:10])
    )


@router.callback_query(F.data.startswith("store:order:"))
async def cb_store_order(call: CallbackQuery, user: User, session: AsyncSession) -> None:
    api, _ = await _get_api(user, session)
    if api is None:
        await call.answer("Магазин не привязан", show_alert=True)
        return
    order_id = int(call.data.rsplit(":", 1)[1])
    await call.answer()
    try:
        order = await api.get_order(order_id)
    except YooMarketError as exc:
        await call.message.answer("⚠️ " + exc.message)
        return
    lines = [f"🧾 <b>Заказ #{order.id}</b>", f"Статус: <b>{order.status}</b>"]
    if order.customer_name:
        lines.append(f"Покупатель: {order.customer_name}")
    if order.created_at:
        lines.append(f"Создан: {order.created_at}")
    await call.message.edit_text("\n".join(lines), reply_markup=order_card_keyboard(order.id))


async def _order_action(
    call: CallbackQuery, user: User, session: AsyncSession, action: str
) -> None:
    api, _ = await _get_api(user, session)
    if api is None:
        await call.answer("Магазин не привязан", show_alert=True)
        return
    order_id = int(call.data.rsplit(":", 1)[1])
    try:
        if action == "work":
            await api.order_work(order_id)
        elif action == "confirm":
            await api.order_confirm(order_id)
        elif action == "refund":
            await api.order_refund(order_id)
        await call.answer("Готово ✅")
    except YooMarketError as exc:
        await call.answer("⚠️ " + exc.message, show_alert=True)
        return
    try:
        order = await api.get_order(order_id)
        lines = [f"🧾 <b>Заказ #{order.id}</b>", f"Статус: <b>{order.status}</b>"]
        if order.customer_name:
            lines.append(f"Покупатель: {order.customer_name}")
        await call.message.edit_text(
            "\n".join(lines), reply_markup=order_card_keyboard(order.id)
        )
    except YooMarketError:
        pass


@router.callback_query(F.data.startswith("store:owork:"))
async def cb_owork(call: CallbackQuery, user: User, session: AsyncSession) -> None:
    await _order_action(call, user, session, "work")


@router.callback_query(F.data.startswith("store:oconfirm:"))
async def cb_oconfirm(call: CallbackQuery, user: User, session: AsyncSession) -> None:
    await _order_action(call, user, session, "confirm")


@router.callback_query(F.data.startswith("store:orefund:"))
async def cb_orefund(call: CallbackQuery, user: User, session: AsyncSession) -> None:
    await _order_action(call, user, session, "refund")


@router.callback_query(F.data == "store:ads")
async def cb_store_ads(call: CallbackQuery, user: User, session: AsyncSession) -> None:
    api, _ = await _get_api(user, session)
    if api is None:
        await call.answer("Магазин не привязан", show_alert=True)
        return
    await call.answer()
    try:
        page = await api.get_ads()
    except YooMarketError as exc:
        await call.message.answer("⚠️ " + exc.message)
        return
    if not page.items:
        await call.message.edit_text("🛒 Лотов пока нет.", reply_markup=store_back_menu())
        return
    lines = ["🛒 <b>Ваши лоты:</b>\n"]
    for ad in page.items[:15]:
        lines.append(f"• #{ad.id} — {ad.title} ({ad.status})")
    await call.message.edit_text("\n".join(lines), reply_markup=store_back_menu())


@router.callback_query(F.data == "store:rebind")
async def cb_store_rebind(
    call: CallbackQuery, user: User, session: AsyncSession, state: FSMContext
) -> None:
    if not await _has_active_sub(user, session):
        await call.answer("Нужна активная подписка", show_alert=True)
        return
    await call.answer()
    await _start_binding(call.message, session, state)
