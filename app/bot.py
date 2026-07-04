"""Создание Bot, Dispatcher, хранилища FSM и регистрация middleware/роутеров.

Хранилище FSM: Redis (если задан REDIS_URL) или встроенное в памяти (локально).
"""
from __future__ import annotations

from typing import Any

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.storage.redis import RedisStorage

from app.handlers import register_handlers
from app.middlewares.db import DbSessionMiddleware
from app.middlewares.throttling import ThrottlingMiddleware


def create_bot(token: str) -> Bot:
    return Bot(
        token=token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )


def create_dispatcher(redis: Any | None = None) -> Dispatcher:
    """Собрать Dispatcher.

    :param redis: экземпляр redis.asyncio.Redis или None (тогда MemoryStorage).
    """
    storage = RedisStorage(redis=redis) if redis is not None else MemoryStorage()
    dp = Dispatcher(storage=storage)

    # Middleware: антифлуд на уровне обновлений, сессия БД — на message/callback.
    dp.update.outer_middleware(ThrottlingMiddleware(redis=redis))
    dp.message.middleware(DbSessionMiddleware())
    dp.callback_query.middleware(DbSessionMiddleware())

    register_handlers(dp)
    return dp
