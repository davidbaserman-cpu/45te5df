"""Тесты приведения значений конфига.

Главное: пустые строки из .env (ADMIN_NOTIFY_CHAT_ID=, DATABASE_URL= и т.д.)
не должны ломать запуск. Запуск: python -m tests.test_config_coerce
Не требует pydantic ␸ проверяет реальные функции из app.config_coerce.
"""
from __future__ import annotations

from app.config_coerce import (
    DEFAULT_DATABASE_URL,
    DEFAULT_WEB_PORT,
    coerce_database_url,
    coerce_optional_int,
    coerce_web_port,
    parse_admin_ids,
)


def main() -> None:
    # ---- ГЛАВНЫЙ КЕЙС: тот самый ADMIN_NOTIFY_CHAT_ID= из .env ----
    assert coerce_optional_int("") is None
    assert coerce_optional_int("   ") is None
    assert coerce_optional_int(None) is None
    assert coerce_optional_int("123") == 123
    assert coerce_optional_int(" 456 ") == 456
    assert coerce_optional_int(789) == 789

    # ---- DATABASE_URL= (пусто) → локальный SQLite ----
    assert coerce_database_url("") == DEFAULT_DATABASE_URL
    assert coerce_database_url("   ") == DEFAULT_DATABASE_URL
    assert coerce_database_url(None) == DEFAULT_DATABASE_URL
    assert coerce_database_url("postgresql+asyncpg://u:p@h/db") == (
        "postgresql+asyncpg://u:p@h/db"
    )

    # ---- WEB_PORT= (пусто) → дефолт ----
    assert coerce_web_port("") == DEFAULT_WEB_PORT
    assert coerce_web_port(None) == DEFAULT_WEB_PORT
    assert coerce_web_port("9090") == 9090
    assert coerce_web_port(8080) == 8080

    # ---- ADMIN_IDS — разбор списка ----
    assert parse_admin_ids("") == []
    assert parse_admin_ids(None) == []
    assert parse_admin_ids("5271241631") == [5271241631]
    assert parse_admin_ids("1, 2 3") == [1, 2, 3]
    assert parse_admin_ids("1,abc,2") == [1, 2]

    print("ALL CONFIG COERCE TESTS PASSED")


if __name__ == "__main__":
    main()
