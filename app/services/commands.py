"""Настройка меню команд Telegram (синяя кнопка «Меню») для быстрой навигации.

Обычным покупателям — базовый набор команд.
Админам (по ID из ADMIN_IDS) — тот же набор + админ-команды.
"""
from __future__ import annotations

from collections.abc import Iterable

from aiogram import Bot
from aiogram.types import (
    BotCommand,
    BotCommandScopeChat,
    BotCommandScopeDefault,
)

from app.logger import get_logger

log = get_logger("services.commands")

# Команды для всех пользователей (покупателей).
USER_COMMANDS: list[BotCommand] = [
    BotCommand(command="start", description="🚀 Запуск и главное меню"),
    BotCommand(command="menu", description="🧭 Главное меню"),
    BotCommand(command="cabinet", description="👤 Личный кабинет"),
    BotCommand(command="shop", description="🏪 Мой магазин"),
    BotCommand(command="buy", description="💳 Купить подписку"),
    BotCommand(command="docs", description="📄 Документы"),
    BotCommand(command="support", description="🆘 Поддержка"),
]

# Дополнительные команды только для админов.
ADMIN_EXTRA_COMMANDS: list[BotCommand] = [
    BotCommand(command="admin", description="⚙️ Админ-панель"),
    BotCommand(command="stats", description="📊 Статистика"),
]


async def set_bot_commands(bot: Bot, admin_ids: Iterable[int] | None = None) -> None:
    """Установить меню команд для всех и персонально для админов."""
    try:
        await bot.set_my_commands(USER_COMMANDS, scope=BotCommandScopeDefault())
    except Exception:  # noqa: BLE001  — меню не критично для работы бота
        log.exception("Не удалось установить базовые команды")
        return
    admin_commands = USER_COMMANDS + ADMIN_EXTRA_COMMANDS
    for tg_id in admin_ids or []:
        try:
            await bot.set_my_commands(
                admin_commands, scope=BotCommandScopeChat(chat_id=tg_id)
            )
        except Exception:  # noqa: BLE001  — напр. админ ещё не начинал чат с ботом
            log.warning("Не удалось установить админ-команды для %s", tg_id)
