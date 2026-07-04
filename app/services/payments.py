"""Бизнес-логика обработки платежей (общая для webhook и сверки)."""
from __future__ import annotations

from decimal import Decimal

from aiogram import Bot
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Payment, PaymentStatus
from app.db.repositories import (
    AdminLogRepo,
    PaymentRepo,
    SubscriptionRepo,
    TariffRepo,
    TextRepo,
    UserRepo,
)
from app.logger import get_logger
from app.config import settings

log = get_logger("payments-service")


async def finalize_successful_payment(
    session: AsyncSession,
    bot: Bot,
    payment: Payment,
    raw_payload: str | None = None,
) -> bool:
    """Идемпотентно активирует подписку по успешному платежу.

    Возвращает True, если платёж был впервые переведён в paid.
    """
    if payment.status == PaymentStatus.paid:
        # Уже обработан — идемпотентность.
        return False

    payments = PaymentRepo(session)
    subs = SubscriptionRepo(session)
    tariffs = TariffRepo(session)
    users = UserRepo(session)
    admin_log = AdminLogRepo(session)
    texts = TextRepo(session)

    tariff = await tariffs.get(payment.tariff_id) if payment.tariff_id else None
    duration = tariff.duration_days if tariff else 30

    await payments.mark_paid(payment, raw_payload=raw_payload)
    subscription = await subs.grant_or_extend(
        user_id=payment.user_id, tariff_id=payment.tariff_id, duration_days=duration
    )
    await admin_log.log(
        admin_id=0,
        action="payment_paid",
        target_user_id=payment.user_id,
        comment=f"payment_id={payment.id} amount={payment.amount} {payment.currency}",
    )

    user = await users.get_by_id(payment.user_id)
    if user:
        success_text = await texts.get("payment_success")
        end = subscription.end_at.strftime("%d.%m.%Y %H:%M") if subscription.end_at else "-"
        try:
            await bot.send_message(
                user.tg_id,
                f"{success_text}\n\n🗓 Действует до: <b>{end}</b>",
            )
        except Exception as exc:  # noqa: BLE001
            log.warning("Не удалось уведомить пользователя %s: %s", user.tg_id, exc)

    # Уведомление админам в отдельный чат.
    if settings.admin_notify_chat_id and user:
        try:
            await bot.send_message(
                settings.admin_notify_chat_id,
                f"💰 Новая оплата: {payment.amount} {payment.currency}\n"
                f"Пользователь: <code>{user.tg_id}</code> (@{user.username or '-'})\n"
                f"Тариф: {tariff.title if tariff else '-'}",
            )
        except Exception as exc:  # noqa: BLE001
            log.warning("Не удалось уведомить админ-чат: %s", exc)
    return True


async def finalize_failed_payment(
    session: AsyncSession,
    bot: Bot,
    payment: Payment,
    raw_payload: str | None = None,
) -> None:
    if payment.status in {PaymentStatus.paid, PaymentStatus.failed}:
        return
    payments = PaymentRepo(session)
    users = UserRepo(session)
    texts = TextRepo(session)
    await payments.mark_failed(payment, raw_payload=raw_payload)
    user = await users.get_by_id(payment.user_id)
    if user:
        try:
            await bot.send_message(user.tg_id, await texts.get("payment_failed"))
        except Exception as exc:  # noqa: BLE001
            log.warning("Не удалось уведомить пользователя %s: %s", user.tg_id, exc)


def amount_matches(payment: Payment, webhook_amount: Decimal | None) -> bool:
    """Проверка соответствия суммы платежа тарифу."""
    if webhook_amount is None:
        return True  # если Platega не прислала сумму — не блокируем
    return abs(Decimal(str(payment.amount)) - webhook_amount) < Decimal("0.01")
