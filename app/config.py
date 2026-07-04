"""Конфигурация приложения. Все значения читаются из .env / переменных окружения.

По умолчанию — локальный режим без внешних сервисов:
• SQLite вместо PostgreSQL (DATABASE_URL);
• встроенное FSM-хранилище вместо Redis (REDIS_URL пустой);
• polling вместо webhook (BASE_WEBHOOK_URL пустой).
Для production заполните эти переменные в .env.

ВАЖНО: пустые строки в .env (например ADMIN_NOTIFY_CHAT_ID=) не должны ломать запуск.
Для этого включён env_ignore_empty=True и добавлены before-валидаторы для числовых полей.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Any

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.config_coerce import (
    DEFAULT_DATABASE_URL,
    DEFAULT_WEB_PORT,
    coerce_database_url,
    coerce_optional_int,
    coerce_web_port,
    parse_admin_ids,
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        # Пустые переменные в .env трактуются как «не задано» → берётся default.
        env_ignore_empty=True,
    )

    # Telegram
    bot_token: str = Field(default="", alias="BOT_TOKEN")
    admin_ids_raw: str = Field(default="", alias="ADMIN_IDS")
    admin_notify_chat_id: int | None = Field(default=None, alias="ADMIN_NOTIFY_CHAT_ID")

    # Webhooks (пустой BASE_WEBHOOK_URL → режим polling)
    base_webhook_url: str = Field(default="", alias="BASE_WEBHOOK_URL")
    webhook_path: str = Field(default="/webhook/telegram", alias="WEBHOOK_PATH")
    webhook_secret: str = Field(default="", alias="WEBHOOK_SECRET")
    platega_webhook_path: str = Field(default="/webhook/platega", alias="PLATEGA_WEBHOOK_PATH")
    web_host: str = Field(default="0.0.0.0", alias="WEB_HOST")
    web_port: int = Field(default=DEFAULT_WEB_PORT, alias="WEB_PORT")

    # Platega
    platega_api_url: str = Field(default="https://app.platega.io/api", alias="PLATEGA_API_URL")
    platega_merchant_id: str = Field(default="", alias="PLATEGA_MERCHANT_ID")
    platega_secret: str = Field(default="", alias="PLATEGA_SECRET")

    # Storage
    # По умолчанию SQLite — файл bot.db рядом с проектом (ничего устанавливать не нужно).
    database_url: str = Field(default=DEFAULT_DATABASE_URL, alias="DATABASE_URL")
    # Пустой → встроенное FSM-хранилище в памяти (без Redis).
    redis_url: str = Field(default="", alias="REDIS_URL")

    # Прочее
    default_currency: str = Field(default="RUB", alias="DEFAULT_CURRENCY")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    # Ссылки (можно переопределить в .env)
    support_url: str = Field(
        default="https://t.me/Za_karali_mertvix", alias="SUPPORT_URL"
    )
    offer_url: str = Field(
        default="https://telegra.ph/Polzovatelskoe-soglashenie-04-01-19",
        alias="OFFER_URL",
    )
    privacy_url: str = Field(
        default="https://telegra.ph/Politika-konfidencialnosti-06-21-31",
        alias="PRIVACY_URL",
    )
    # Опциональный стикер приветствия (file_id). Пусто — стикер не отправляется.
    welcome_sticker_id: str = Field(default="", alias="WELCOME_STICKER_ID")

    # ---- Валидаторы: пустые строки не должны ломать числовые/URL поля ----
    @field_validator("admin_notify_chat_id", mode="before")
    @classmethod
    def _v_admin_notify(cls, v: Any) -> int | None:
        return coerce_optional_int(v)

    @field_validator("database_url", mode="before")
    @classmethod
    def _v_database_url(cls, v: Any) -> str:
        return coerce_database_url(v)

    @field_validator("web_port", mode="before")
    @classmethod
    def _v_web_port(cls, v: Any) -> int:
        return coerce_web_port(v)

    @property
    def admin_ids(self) -> list[int]:
        return parse_admin_ids(self.admin_ids_raw)

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def use_redis(self) -> bool:
        return bool(self.redis_url.strip())

    @property
    def use_webhook(self) -> bool:
        return bool(self.base_webhook_url.strip())

    @property
    def telegram_webhook_url(self) -> str:
        return f"{self.base_webhook_url.rstrip('/')}{self.webhook_path}"

    def is_admin(self, tg_id: int) -> bool:
        return tg_id in self.admin_ids


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]


settings = get_settings()
