"""Сервисный слой подписок: выдача доступа после оплаты и уведомления."""
from __future__ import annotations

from aiogram import Bot
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Payment
from app.db.repositories import (
    StoreRepo,
    SubscriptionRepo,
    TariffRepo,
    TextRepo,
    UserRepo,
)
from app.keyboards.store import bind_start_keyboard
from app.logger import get_logger

log = get_logger("services.subscriptions")


async def activate_subscription_for_payment(
    session: AsyncSession, bot: Bot, payment: Payment
) -> None:
    """Продлевает/выдаёт подписку по оплаченному платежу и уведомляет пользователя.

    После успешной оплаты, если магазин YooMarket ещё не привязан,
    предлагаем привязать его (FSM-диалог внутри Telegram).
    """
    tariff = await TariffRepo(session).get(payment.tariff_id)
    if tariff is None:
        log.error("Тариф %s не найден для платежа %s", payment.tariff_id, payment.id)
        return
    subs = SubscriptionRepo(session)
    sub = await subs.grant_or_extend(
        user_id=payment.user_id,
        tariff_id=tariff.id,
        duration_days=tariff.duration_days,
    )
    user = await UserRepo(session).get_by_id(payment.user_id)
    if user is None:
        return
    end = sub.end_at.strftime("%d.%m.%Y %H:%M") if sub.end_at else "-"
    template = await TextRepo(session).get("payment_success")
    try:
        await bot.send_message(user.tg_id, template.format(end=end, tariff=tariff.title))
    except Exception as exc:  # noqa: BLE001
        log.warning("Не удалось уведомить пользователя %s: %s", user.tg_id, exc)
        return

    # После оплаты — предлагаем привязать магазин, если ещё не привязан.
    store = await StoreRepo(session).get_by_user(user.id)
    if store is None:
        prompt = await TextRepo(session).get("store_bind_after_payment")
        try:
            await bot.send_message(user.tg_id, prompt, reply_markup=bind_start_keyboard())
        except Exception as exc:  # noqa: BLE001
            log.warning("Не удалось отправить предложение привязки %s: %s", user.tg_id, exc)
