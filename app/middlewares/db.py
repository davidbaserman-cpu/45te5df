"""Middleware, прокидывающий сессию БД и объект User в хендлеры."""
from __future__ import annotations

from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

from app.config import settings
from app.db.base import session_factory
from app.db.repositories import UserRepo


class DbSessionMiddleware(BaseMiddleware):
    """Открывает сессию на каждое обновление и гарантирует наличие пользователя."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        async with session_factory() as session:
            data["session"] = session
            tg_user = data.get("event_from_user")
            if tg_user is not None and not tg_user.is_bot:
                repo = UserRepo(session)
                user = await repo.get_or_create(
                    tg_id=tg_user.id,
                    username=tg_user.username,
                    full_name=tg_user.full_name,
                    is_admin=settings.is_admin(tg_user.id),
                )
                data["user"] = user
            try:
                result = await handler(event, data)
                await session.commit()
                return result
            except Exception:
                await session.rollback()
                raise
