"""Клавиатуры админ-панели."""
from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.db.models import MandatoryChannel, Tariff


def admin_menu() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="📊 Статистика", callback_data="admin:stats"))
    builder.row(
        InlineKeyboardButton(text="👥 Пользователи", callback_data="admin:users"),
        InlineKeyboardButton(text="💰 Тарифы", callback_data="admin:tariffs"),
    )
    builder.row(
        InlineKeyboardButton(text="📢 Каналы", callback_data="admin:channels"),
        InlineKeyboardButton(text="📣 Рассылка", callback_data="admin:broadcast"),
    )
    builder.row(
        InlineKeyboardButton(text="📝 Тексты бота", callback_data="admin:texts"),
        InlineKeyboardButton(text="🧾 Экспорт CSV", callback_data="admin:export"),
    )
    return builder.as_markup()


def back_to_admin() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="⬅️ В админ-панель", callback_data="admin:menu"))
    return builder.as_markup()


def tariffs_admin_keyboard(tariffs: list[Tariff]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for t in tariffs:
        flag = "🟢" if t.is_active else "⚪️"
        builder.row(
            InlineKeyboardButton(
                text=f"{flag} {t.title} ({t.duration_days}д, {t.price:g} {t.currency})",
                callback_data=f"admin:tariff_toggle:{t.id}",
            )
        )
    builder.row(InlineKeyboardButton(text="➕ Добавить тариф", callback_data="admin:tariff_add"))
    builder.row(InlineKeyboardButton(text="⬅️ В админ-панель", callback_data="admin:menu"))
    return builder.as_markup()


def channels_admin_keyboard(channels: list[MandatoryChannel]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for ch in channels:
        flag = "🟢" if ch.is_active else "⚪️"
        builder.row(
            InlineKeyboardButton(
                text=f"{flag} {ch.title}",
                callback_data="noop",
            ),
            InlineKeyboardButton(text="🗑", callback_data=f"admin:channel_del:{ch.id}"),
        )
    builder.row(InlineKeyboardButton(text="➕ Добавить канал", callback_data="admin:channel_add"))
    builder.row(InlineKeyboardButton(text="⬅️ В админ-панель", callback_data="admin:menu"))
    return builder.as_markup()


def broadcast_filter_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="👥 Всем", callback_data="admin:bc_filter:all"),
    )
    builder.row(
        InlineKeyboardButton(text="✅ Активным", callback_data="admin:bc_filter:active"),
        InlineKeyboardButton(text="⏰ Истёкшим", callback_data="admin:bc_filter:expired"),
    )
    builder.row(InlineKeyboardButton(text="⬅️ В админ-панель", callback_data="admin:menu"))
    return builder.as_markup()


def texts_admin_keyboard(keys: list[str]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for key in keys:
        builder.row(
            InlineKeyboardButton(text=f"✏️ {key}", callback_data=f"admin:text_edit:{key}")
        )
    builder.row(InlineKeyboardButton(text="⬅️ В админ-панель", callback_data="admin:menu"))
    return builder.as_markup()


def text_editor_keyboard(key: str) -> InlineKeyboardMarkup:
    """Панель редактора конкретного текста."""
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(
            text="✏️ Изменить текст", callback_data=f"admin:text_write:{key}"
        )
    )
    builder.row(
        InlineKeyboardButton(
            text="🔄 Сбросить к стандартному",
            callback_data=f"admin:text_reset:{key}",
        )
    )
    builder.row(
        InlineKeyboardButton(text="⬅️ К шаблонам", callback_data="admin:texts")
    )
    return builder.as_markup()


def broadcast_confirm_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="✅ Отправить всем", callback_data="admin:bc_send"),
    )
    builder.row(
        InlineKeyboardButton(text="❌ Отмена", callback_data="admin:menu"),
    )
    return builder.as_markup()
