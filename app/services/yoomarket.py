"""Асинхронный клиент YooMarket Seller API v1 (aiohttp).

Базовый адрес: https://api.yoo.market/integration/v1
Авторизация: заголовок Authorization: Bearer {api_key}.
Используется для привязки магазина продавца и работы с ним из Telegram-бота.
"""
from __future__ import annotations

import json as _json
from dataclasses import dataclass, field
from typing import Any

import aiohttp

from app.logger import get_logger

log = get_logger("services.yoomarket")

DEFAULT_BASE_URL = "https://api.yoo.market/integration/v1"


class YooMarketError(Exception):
    """Базовая ошибка API YooMarket."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class YooMarketAuthError(YooMarketError):
    """Ошибка авторизации (неверный ключ / нет доступа)."""


def _to_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


@dataclass
class Shop:
    id: int
    title: str

    @classmethod
    def from_check(cls, data: dict[str, Any]) -> "Shop":
        data = data or {}
        shop = data.get("shop") or {}
        return cls(id=_to_int(shop.get("id")), title=str(shop.get("title", "")))


@dataclass
class Order:
    id: int
    status: str
    chat_id: Any
    customer_name: str
    created_at: Any
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Order":
        data = data or {}
        customer = data.get("customer") or {}
        return cls(
            id=_to_int(data.get("id")),
            status=str(data.get("status", "")),
            chat_id=data.get("chat_id"),
            customer_name=str(customer.get("name", "")),
            created_at=data.get("created_at"),
            raw=data,
        )


@dataclass
class Ad:
    id: int
    title: str
    status: str
    views: Any = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Ad":
        data = data or {}
        return cls(
            id=_to_int(data.get("id")),
            title=str(data.get("title", "")),
            status=str(data.get("status", "")),
            views=data.get("views"),
        )


@dataclass
class Page:
    items: list[Any]
    has_more: bool = False
    next_cursor: Any = None

    @classmethod
    def parse(cls, payload: dict[str, Any], item_cls) -> "Page":
        payload = payload or {}
        data = payload.get("data") or []
        meta = payload.get("meta") or {}
        links = payload.get("links") or {}
        return cls(
            items=[item_cls.from_dict(x) for x in data],
            has_more=bool(meta.get("has_more", False)),
            next_cursor=links.get("next_cursor"),
        )


class YooMarketAPI:
    """Клиент YooMarket Seller API для конкретного продавца."""

    def __init__(self, api_key: str, base_url: str | None = None, timeout: int = 20) -> None:
        self.api_key = (api_key or "").strip()
        self.base_url = (base_url or DEFAULT_BASE_URL).rstrip("/")
        self._timeout = aiohttp.ClientTimeout(total=timeout)

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": "Bearer " + self.api_key,
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": "SubscriptionBot/1.0",
        }

    async def _request(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not self.api_key:
            raise YooMarketAuthError("Не задан API-ключ YooMarket.", status_code=401)
        url = self.base_url + path
        try:
            async with aiohttp.ClientSession(timeout=self._timeout) as session:
                async with session.request(
                    method.upper(),
                    url,
                    params=params,
                    json=json_body,
                    headers=self._headers(),
                ) as resp:
                    status = resp.status
                    text = await resp.text()
                    if 200 <= status < 300:
                        if not text:
                            return {}
                        try:
                            return _json.loads(text)
                        except ValueError:
                            return {}
                    self._raise_for_status(status, text)
                    return {}
        except aiohttp.ClientError as exc:
            raise YooMarketError("Ошибка сети: " + str(exc))

    @staticmethod
    def _raise_for_status(status: int, text: str) -> None:
        message = (text or "")[:300]
        try:
            payload = _json.loads(text) if text else {}
            if isinstance(payload, dict):
                message = payload.get("message") or payload.get("error") or message
        except ValueError:
            pass
        if status == 401:
            raise YooMarketAuthError(message or "Ошибка авторизации.", status_code=401)
        if status == 403:
            raise YooMarketAuthError(message or "Доступ запрещён.", status_code=403)
        if status == 404:
            raise YooMarketError(message or "Ресурс не найден.", status_code=404)
        raise YooMarketError("HTTP " + str(status) + ": " + (message or "ошибка API"), status_code=status)

    # ------------------------------------------------------------------ auth
    async def check(self) -> Shop:
        """GET /check — проверка токена, информация о магазине."""
        return Shop.from_check(await self._request("GET", "/check"))

    # ---------------------------------------------------------------- orders
    async def get_orders(self, cursor: str | None = None, statuses: list[str] | None = None) -> Page:
        params: dict[str, Any] = {}
        if cursor:
            params["cursor"] = cursor
        if statuses:
            params["status"] = ",".join(statuses)
        return Page.parse(await self._request("GET", "/orders", params=params), Order)

    async def get_order(self, order_id: int) -> Order:
        return Order.from_dict(await self._request("GET", "/orders/" + str(order_id)))

    async def order_work(self, order_id: int) -> dict[str, Any]:
        return await self._request("POST", "/orders/" + str(order_id) + "/work")

    async def order_confirm(self, order_id: int) -> dict[str, Any]:
        return await self._request("POST", "/orders/" + str(order_id) + "/confirm")

    async def order_refund(self, order_id: int) -> dict[str, Any]:
        return await self._request("POST", "/orders/" + str(order_id) + "/refund")

    # ------------------------------------------------------------------- ads
    async def get_ads(self, cursor: str | None = None) -> Page:
        params: dict[str, Any] = {}
        if cursor:
            params["cursor"] = cursor
        return Page.parse(await self._request("GET", "/ads", params=params), Ad)

    async def get_ad(self, ad_id: int) -> Ad:
        return Ad.from_dict(await self._request("GET", "/ads/" + str(ad_id)))

    # ----------------------------------------------------------------- chats
    async def send_message(self, chat_id: int, text: str) -> dict[str, Any]:
        text = (text or "").strip()
        if not text:
            raise YooMarketError("Пустое сообщение отправить нельзя.")
        return await self._request(
            "POST", "/chats/" + str(chat_id) + "/sendMessage", json_body={"text": text[:1500]}
        )
