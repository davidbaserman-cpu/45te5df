"""Rate-limit (антифлуд).

Защищает от спама кнопками (например, «Я подписался» и создание платежей).
Если Redis не передан — используется простой внутрипамятный лимитер.
"""
from __future__ import annotations

import time
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, TelegramObject, Update

from app.logger import get_logger

log = get_logger("throttling")


class ThrottlingMiddleware(BaseMiddleware):
    """Ограничивает частоту событий от одного пользователя."""

    def __init__(self, redis: Any | None = None, rate_limit: float = 0.7) -> None:
        self.redis = redis
        self.rate_limit = rate_limit
        # Внутрипамятный fallback: user_id -> время последнего события.
        self._last_seen: dict[int, float] = {}
        super().__init__()

    def _allow_in_memory(self, user_id: int) -> bool:
        now = time.monotonic()
        last = self._last_seen.get(user_id, 0.0)
        if now - last < self.rate_limit:
            return False
        self._last_seen[user_id] = now
        # Лёгкая очистка, чтобы словарь не рос бесконечно.
        if len(self._last_seen) > 10000:
            cutoff = now - 60
            self._last_seen = {
                uid: ts for uid, ts in self._last_seen.items() if ts > cutoff
            }
        return True

    async def _allow(self, user_id: int) -> bool:
        if self.redis is None:
            return self._allow_in_memory(user_id)
        key = f"throttle:{user_id}"
        try:
            # SET NX с TTL — если ключ уже есть, значит пришло слишком быстро.
            allowed = await self.redis.set(
                key, 1, px=int(self.rate_limit * 1000), nx=True
            )
            return bool(allowed)
        except Exception as exc:  # noqa: BLE001  — не падаем из-за Redis
            log.warning("Redis throttling недоступен, fallback в память: %s", exc)
            return self._allow_in_memory(user_id)

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = data.get("event_from_user")
        if user is None:
            return await handler(event, data)
        if await self._allow(user.id):
            return await handler(event, data)
        # Молча гасим частые нажатия, коллбэки — с ответом.
        update = event if isinstance(event, Update) else None
        callback = update.callback_query if update else None
        if isinstance(callback, CallbackQuery):
            try:
                await callback.answer("Не так быстро 🙂", show_alert=False)
            except Exception:  # noqa: BLE001
                pass
        return None
