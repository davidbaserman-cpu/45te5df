"""aiohttp-приложение с двумя вебхуками:

1. /webhook/telegram — обновления от Telegram (через aiogram SimpleRequestHandler).
2. /webhook/platega  — уведомления об оплате от Platega.

Для Platega проверяем подпись, идемпотентность (по platega_payment_id и статусу)
и совпадение суммы с сохранённым платежом.
"""
from __future__ import annotations

import json
from decimal import Decimal

from aiogram import Bot, Dispatcher
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web

from app.config import settings
from app.db.base import session_factory
from app.db.repositories import PaymentRepo
from app.logger import get_logger
from app.services.platega import PlategaClient, normalize_status
from app.services.subscriptions import activate_subscription_for_payment

log = get_logger("web.webhooks")


async def platega_webhook(request: web.Request) -> web.Response:
    raw = await request.read()
    signature = (
        request.headers.get("X-Signature")
        or request.headers.get("X-Api-Signature")
        or request.headers.get("Signature")
        or ""
    )
    client: PlategaClient = request.app["platega"]
    if not client.verify_signature(raw, signature):
        log.warning("Platega webhook: неверная подпись")
        return web.json_response({"error": "invalid signature"}, status=403)

    try:
        payload = json.loads(raw.decode("utf-8"))
    except json.JSONDecodeError:
        return web.json_response({"error": "bad json"}, status=400)

    platega_id = (
        payload.get("paymentId")
        or payload.get("id")
        or payload.get("transactionId")
    )
    raw_status = payload.get("status") or payload.get("state") or ""
    status = normalize_status(str(raw_status))
    if not platega_id:
        return web.json_response({"error": "no payment id"}, status=400)

    bot: Bot = request.app["bot"]
    async with session_factory() as session:
        payments = PaymentRepo(session)
        payment = await payments.get_by_platega_id(str(platega_id))
        if payment is None:
            log.warning("Platega webhook: платёж %s не найден", platega_id)
            return web.json_response({"ok": True})

        # Идемпотентность: уже обработанный оплаченный платёж не трогаем.
        if payment.status.value == "paid":
            return web.json_response({"ok": True})

        if status == "paid":
            # Проверка суммы (если Platega прислала).
            amount_raw = payload.get("amount")
            if amount_raw is not None:
                try:
                    if Decimal(str(amount_raw)) != Decimal(str(payment.amount)):
                        log.error(
                            "Platega webhook: сумма не совпадает (%s != %s)",
                            amount_raw,
                            payment.amount,
                        )
                        return web.json_response({"error": "amount mismatch"}, status=400)
                except Exception:  # noqa: BLE001
                    pass
            await payments.mark_paid(payment, raw_payload=payload)
            await activate_subscription_for_payment(session, bot, payment)
        elif status in ("failed", "refunded"):
            await payments.mark_failed(payment, raw_payload=payload)
        await session.commit()

    return web.json_response({"ok": True})


def build_app(bot: Bot, dp: Dispatcher) -> web.Application:
    app = web.Application()
    app["bot"] = bot
    app["platega"] = PlategaClient()

    # Telegram webhook через aiogram.
    SimpleRequestHandler(
        dispatcher=dp,
        bot=bot,
        secret_token=settings.webhook_secret or None,
    ).register(app, path=settings.webhook_path)

    app.router.add_post(settings.platega_webhook_path, platega_webhook)

    async def health(_: web.Request) -> web.Response:
        return web.json_response({"status": "ok"})

    app.router.add_get("/health", health)

    setup_application(app, dp, bot=bot)
    return app
