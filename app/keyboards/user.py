"""Клавиатуры пользовательской части."""
from __future__ import annotations

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder

from app.db.models import MandatoryChannel, Tariff


def main_menu(is_admin: bool = False) -> ReplyKeyboardMarkup:
    """Главное меню (reply-клавиатура)."""
    builder = ReplyKeyboardBuilder()
    builder.row(
        KeyboardButton(text="👤 Личный кабинет"),
        KeyboardButton(text="🏪 Мой магазин"),
    )
    builder.row(
        KeyboardButton(text="💳 Купить подписку"),
        KeyboardButton(text="💰 Тарифы"),
    )
    builder.row(
        KeyboardButton(text="📄 Документы"),
        KeyboardButton(text="🆘 Поддержка"),
    )
    if is_admin:
        builder.row(KeyboardButton(text="⚙️ Админ-панель"))
    return builder.as_markup(resize_keyboard=True, input_field_placeholder="Выберите пункт меню…")


def documents_keyboard(offer_url: str, privacy_url: str) -> InlineKeyboardMarkup:
    """Одна кнопка «Документы» → две ссылки-кнопки."""
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="📜 Пользовательское соглашение", url=offer_url)
    )
    builder.row(
        InlineKeyboardButton(text="🔒 Политика конфиденциальности", url=privacy_url)
    )
    return builder.as_markup()


def support_keyboard(support_url: str) -> InlineKeyboardMarkup:
    """Кнопка-ссылка на оператора поддержки."""
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="✍️ Написать в поддержку", url=support_url)
    )
    return builder.as_markup()


def channels_keyboard(channels: list[MandatoryChannel]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for ch in channels:
        url = ch.username_or_link
        if url.startswith("@"):
            url = "https://t.me/" + url[1:]
        builder.row(InlineKeyboardButton(text="📢 " + ch.title, url=url))
    builder.row(
        InlineKeyboardButton(text="✅ Я подписался", callback_data="check_subscription")
    )
    return builder.as_markup()


def tariffs_keyboard(tariffs: list[Tariff]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for t in tariffs:
        price = f"{t.price:g} {t.currency}"
        builder.row(
            InlineKeyboardButton(
                text=f"🔹 {t.title} — {price}",
                callback_data=f"buy:{t.id}",
            )
        )
    return builder.as_markup()


def confirm_payment_keyboard(tariff_id: int) -> InlineKeyboardMarkup:
    """Подтверждение оплаты. Документы — только в меню «📄 Документы»."""
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(
            text="✅ Согласен и оплатить", callback_data=f"pay:{tariff_id}"
        )
    )
    builder.row(
        InlineKeyboardButton(text="⬅️ Назад к тарифам", callback_data="open_tariffs")
    )
    return builder.as_markup()


def pay_link_keyboard(url: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="💳 Перейти к оплате", url=url))
    return builder.as_markup()


def renew_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="🔁 Продлить подписку", callback_data="open_tariffs")
    )
    return builder.as_markup()
