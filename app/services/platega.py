"""Клиент платёжного агрегатора Platega и верификация вебхуков.

ВНИМАНИЕ: точные поля и формат подписи нужно сверить с актуальной
документацией Platega в личном кабинете. Методы вынесены в отдельный
класс, чтобы легко адаптировать под реальный API.
"""
from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass
from decimal import Decimal

import aiohttp

from app.config import settings
from app.logger import get_logger

log = get_logger("platega")


@dataclass(slots=True)
class PlategaPayment:
    payment_id: str
    payment_url: str
    status: str


class PlategaError(Exception):
    pass


class PlategaClient:
    def __init__(
        self,
        api_url: str | None = None,
        merchant_id: str | None = None,
        secret: str | None = None,
    ) -> None:
        self.api_url = (api_url or settings.platega_api_url).rstrip("/")
        self.merchant_id = merchant_id or settings.platega_merchant_id
        self.secret = secret or settings.platega_secret

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "X-MerchantId": self.merchant_id,
            "X-Secret": self.secret,
        }

    async def create_payment(
        self,
        *,
        internal_payment_id: int,
        amount: Decimal,
        currency: str,
        description: str,
        return_url: str,
    ) -> PlategaPayment:
        """Создаёт платёж в Platega и возвращает ссылку на оплату."""
        payload = {
            "paymentMethod": 1,
            "amount": float(amount),
            "currency": currency,
            "description": description,
            "orderId": str(internal_payment_id),
            "return": return_url,
            "failedUrl": return_url,
            "payload": str(internal_payment_id),
        }
        url = f"{self.api_url}/transaction/process"
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    url, json=payload, headers=self._headers(), timeout=aiohttp.ClientTimeout(total=30)
                ) as resp:
                    data = await resp.json(content_type=None)
                    if resp.status >= 400:
                        raise PlategaError(f"Platega HTTP {resp.status}: {data}")
        except aiohttp.ClientError as exc:  # сетевые ошибки
            raise PlategaError(f"Ошибка сети Platega: {exc}") from exc

        payment_id = str(data.get("id") or data.get("transactionId") or "")
        payment_url = data.get("redirect") or data.get("paymentUrl") or data.get("url") or ""
        if not payment_id or not payment_url:
            raise PlategaError(f"Platega вернула неожиданный ответ: {data}")
        return PlategaPayment(payment_id=payment_id, payment_url=payment_url, status="pending")

    async def get_payment_status(self, platega_payment_id: str) -> str:
        """Запрашивает статус платежа (для сверки зависших платежей).

        Возвращает нормализованный статус: paid | pending | failed.
        """
        url = f"{self.api_url}/transaction/{platega_payment_id}"
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    url, headers=self._headers(), timeout=aiohttp.ClientTimeout(total=30)
                ) as resp:
                    data = await resp.json(content_type=None)
        except aiohttp.ClientError as exc:
            raise PlategaError(f"Ошибка сети Platega: {exc}") from exc
        return normalize_status(str(data.get("status", "")))

    def verify_signature(self, raw_body: bytes, signature: str | None) -> bool:
        """Проверка подписи вебхука (HMAC-SHA256 от тела запроса).

        Адаптируйте под реальную схему Platega, если она отличается.
        """
        if not signature:
            return False
        expected = hmac.new(
            self.secret.encode("utf-8"), raw_body, hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(expected, signature.strip().lower())


def normalize_status(raw: str) -> str:
    raw = (raw or "").strip().upper()
    if raw in {"PAID", "SUCCESS", "CONFIRMED", "COMPLETED", "1"}:
        return "paid"
    if raw in {"FAILED", "CANCELED", "CANCELLED", "ERROR", "EXPIRED", "DECLINED"}:
        return "failed"
    if raw in {"REFUNDED", "REFUND"}:
        return "refunded"
    return "pending"
