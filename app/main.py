"""Точка входа.

Автовыбор режима:
• если задан BASE_WEBHOOK_URL — production-режим webhook (aiohttp-сервер);
• иначе — локальный режим long-polling (ничего внешнего не нужно).

Хранилище: Redis (если задан REDIS_URL) или память.
БД: PostgreSQL (если задан DATABASE_URL) или SQLite-файл bot.db.

Консоль / .env нужны ТОЛЬКО админу для одноразовой настройки токена и ADMIN_IDS.
Всё остальное (подписка, оплата, привязка магазина) — внутри Telegram-бота.

ВАЖНО: все тяжёлые/внешние импорты выполняются ВНУТРИ try/except, чтобы любая
ошибка запуска (в т.ч. отсутствующая зависимость) попадала в error.log, а не
роняла процесс молча до настройки логгера.
"""
from __future__ import annotations

import asyncio
import logging
import sys
import traceback
from datetime import datetime
from typing import Any

ERROR_LOG_FILE = "error.log"

# Плейсхолдеры токена из .env.example — считаются «токен не задан».
_PLACEHOLDER_TOKENS = {
    "",
    "123456:AA-your-bot-token",
    "PASTE_YOUR_TOKEN_HERE",
    "YOUR_BOT_TOKEN",
}


def _bootstrap_logger() -> logging.Logger:
    """Минимальный логгер на stdlib — работает, даже если app.* не импортируется."""
    logger = logging.getLogger("startup")
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(
            logging.Formatter("%(asctime)s | %(levelname)-8s | %(message)s")
        )
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger


def _write_crash(exc: BaseException) -> None:
    """Записать полный traceback в error.log и в консоль."""
    tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    try:
        _bootstrap_logger().critical("Фатальная ошибка при запуске:\n%s", tb)
    except Exception:  # noqa: BLE001
        print(tb)
    try:
        with open(ERROR_LOG_FILE, "a", encoding="utf-8") as fh:
            fh.write("\n===== " + datetime.now().isoformat(timespec="seconds") + " =====\n")
            fh.write(tb)
    except Exception:  # noqa: BLE001
        pass


def _check_token(settings: Any, log: logging.Logger) -> None:
    token = (settings.bot_token or "").strip()
    if token in _PLACEHOLDER_TOKENS:
        log.error(
            "BOT_TOKEN не задан. Откройте файл .env (или запустите Setup.bat) и впишите "
            "токен от @BotFather в строку BOT_TOKEN=... , а свой Telegram ID — в ADMIN_IDS=..."
        )
        sys.exit(2)
    if not settings.admin_ids:
        log.warning(
            "ADMIN_IDS пустой — админ-панель будет недоступна. Укажите свой Telegram ID в ADMIN_IDS."
        )


async def _prepare_database() -> None:
    from app.db.base import Base, engine, session_factory
    from app.db.seed import run_seed

    # Создаём таблицы (для SQLite / первого запуска). В production схема — через Alembic.
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with session_factory() as session:
        await run_seed(session)


def _make_redis(settings: Any, log: logging.Logger) -> Any | None:
    """Вернуть Redis-клиент или None (тогда FSM хранится в памяти)."""
    if not settings.use_redis:
        log.info("REDIS_URL не задан — FSM хранится в памяти (локальный режим).")
        return None
    from redis.asyncio import Redis

    return Redis.from_url(settings.redis_url)


async def run_polling(settings: Any, log: logging.Logger) -> None:
    """Режим long-polling — локальный запуск."""
    from app.bot import create_bot, create_dispatcher
    from app.scheduler.jobs import setup_scheduler
    from app.services.commands import set_bot_commands

    redis = _make_redis(settings, log)
    bot = create_bot(settings.bot_token)
    dp = create_dispatcher(redis)
    scheduler = setup_scheduler(bot)
    await _prepare_database()
    await set_bot_commands(bot, settings.admin_ids)
    scheduler.start()
    try:
        await bot.delete_webhook(drop_pending_updates=True)
        log.info("Запуск в режиме polling")
        await dp.start_polling(bot)
    finally:
        scheduler.shutdown(wait=False)
        await bot.session.close()
        if redis is not None:
            await redis.aclose()


def run_webhook(settings: Any, log: logging.Logger) -> None:
    """Режим webhook — production."""
    from aiohttp import web

    from app.bot import create_bot, create_dispatcher
    from app.scheduler.jobs import setup_scheduler
    from app.web.webhooks import build_app

    redis = _make_redis(settings, log)
    bot = create_bot(settings.bot_token)
    dp = create_dispatcher(redis)
    scheduler = setup_scheduler(bot)

    app = build_app(bot, dp)

    async def on_startup(_: "web.Application") -> None:
        from app.services.commands import set_bot_commands

        await _prepare_database()
        await set_bot_commands(bot, settings.admin_ids)
        scheduler.start()
        url = settings.base_webhook_url.rstrip("/") + settings.webhook_path
        await bot.set_webhook(
            url=url,
            secret_token=settings.webhook_secret or None,
            drop_pending_updates=True,
        )
        log.info("Webhook установлен: %s", url)

    async def on_cleanup(_: "web.Application") -> None:
        scheduler.shutdown(wait=False)
        await bot.session.close()
        if redis is not None:
            await redis.aclose()

    app.on_startup.append(on_startup)
    app.on_cleanup.append(on_cleanup)

    web.run_app(app, host=settings.web_host, port=settings.web_port)


def _run() -> None:
    """Вся работа с внешними зависимостями — внутри try вызывающего main()."""
    from app.config import settings
    from app.logger import get_logger, setup_logging

    setup_logging()
    log = get_logger("main")

    _check_token(settings, log)
    if settings.use_webhook:
        run_webhook(settings, log)
    else:
        asyncio.run(run_polling(settings, log))


def main() -> None:
    """Точка входа с перехватом любых ошибок и логированием в error.log."""
    try:
        _run()
    except (KeyboardInterrupt, SystemExit):
        # Нормальное завершение или осознанный выход (например, нет токена).
        raise
    except BaseException as exc:  # noqa: BLE001
        _write_crash(exc)
        # Трейсбек уже в error.log — выходим с кодом ошибки, а не падаем молча.
        sys.exit(1)


if __name__ == "__main__":
    main()
