"""Чистые функции приведения значений конфига (без зависимости от pydantic).

Вынесены отдельно, чтобы их можно было покрыть юнит-тестами без установки библиотек.
Главная цель: пустые строки в .env (например ADMIN_NOTIFY_CHAT_ID=) не должны ронять запуск.
"""
from __future__ import annotations

from typing import Any

DEFAULT_DATABASE_URL = "sqlite+aiosqlite:///./bot.db"
DEFAULT_WEB_PORT = 8080


def is_blank(value: Any) -> bool:
    """True для None и пустых/пробельных строк."""
    return value is None or (isinstance(value, str) and value.strip() == "")


def coerce_optional_int(value: Any) -> int | None:
    """Пустая строка/None → None; иначе привести к int."""
    if is_blank(value):
        return None
    if isinstance(value, int):
        return value
    return int(str(value).strip())


def coerce_database_url(value: Any) -> str:
    """Пустая строка → локальный SQLite по умолчанию."""
    if is_blank(value):
        return DEFAULT_DATABASE_URL
    return str(value).strip()


def coerce_web_port(value: Any) -> int:
    """Пустая строка → порт по умолчанию."""
    if is_blank(value):
        return DEFAULT_WEB_PORT
    if isinstance(value, int):
        return value
    return int(str(value).strip())


def parse_admin_ids(raw: str | None) -> list[int]:
    """Строка вида '1, 2 3' → [1, 2, 3]; пусто/мусор → []."""
    if not raw:
        return []
    parts = raw.replace(",", " ").split()
    result: list[int] = []
    for part in parts:
        part = part.strip()
        if not part:
            continue
        try:
            result.append(int(part))
        except ValueError:
            continue
    return result
