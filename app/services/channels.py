"""Проверка подписки на обязательные каналы."""
from __future__ import annotations

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

from app.db.models import MandatoryChannel
from app.logger import get_logger

log = get_logger("channels")

_OK_STATUSES = {"member", "administrator", "creator"}


async def get_missing_channels(
    bot: Bot, user_tg_id: int, channels: list[MandatoryChannel]
) -> list[MandatoryChannel]:
    """Возвращает список каналов, на которые пользователь НЕ подписан."""
    missing: list[MandatoryChannel] = []
    for channel in channels:
        try:
            member = await bot.get_chat_member(channel.chat_id, user_tg_id)
            if member.status not in _OK_STATUSES:
                missing.append(channel)
        except TelegramAPIError as exc:
            # Бот не админ канала / канал не найден — считаем непройденным и логируем.
            log.warning(
                "Не удалось проверить канал %s (chat_id=%s): %s. "
                "Проверьте, что бот — администратор канала.",
                channel.title,
                channel.chat_id,
                exc,
            )
            missing.append(channel)
    return missing


async def is_subscribed_all(
    bot: Bot, user_tg_id: int, channels: list[MandatoryChannel]
) -> bool:
    if not channels:
        return True
    missing = await get_missing_channels(bot, user_tg_id, channels)
    return len(missing) == 0
