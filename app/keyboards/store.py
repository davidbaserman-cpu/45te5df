"""Клавиатуры раздела «Мой магазин» (YooMarket)."""
from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def bind_start_keyboard() -> InlineKeyboardMarkup:
    """Кнопка запуска привязки (показывается после оплаты)."""
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(
            text="🔗 Привязать магазин YooMarket", callback_data="store:bind_start"
        )
    )
    return builder.as_markup()


def bind_cancel_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="❌ Отмена", callback_data="store:bind_cancel"))
    return builder.as_markup()


def store_menu() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="🧾 Заказы", callback_data="store:orders"),
        InlineKeyboardButton(text="🛒 Лоты", callback_data="store:ads"),
    )
    builder.row(InlineKeyboardButton(text="ℹ️ О магазине", callback_data="store:info"))
    builder.row(
        InlineKeyboardButton(text="🔁 Перепривязать магазин", callback_data="store:rebind")
    )
    return builder.as_markup()


def store_back_menu() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="⬅️ В меню магазина", callback_data="store:menu")
    )
    return builder.as_markup()


def orders_keyboard(orders) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for order in orders:
        builder.row(
            InlineKeyboardButton(
                text=f"#{order.id} • {order.status}",
                callback_data=f"store:order:{order.id}",
            )
        )
    builder.row(
        InlineKeyboardButton(text="⬅️ В меню магазина", callback_data="store:menu")
    )
    return builder.as_markup()


def order_card_keyboard(order_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="▶️ В работу", callback_data=f"store:owork:{order_id}"),
        InlineKeyboardButton(text="✅ Подтвердить", callback_data=f"store:oconfirm:{order_id}"),
    )
    builder.row(
        InlineKeyboardButton(text="↩️ Возврат", callback_data=f"store:orefund:{order_id}")
    )
    builder.row(InlineKeyboardButton(text="⬅️ К заказам", callback_data="store:orders"))
    return builder.as_markup()
