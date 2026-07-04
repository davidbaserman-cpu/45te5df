"""Фоновые задачи APScheduler.

• expire_subscriptions   — каждый час: переводит истёкшие подписки в expired + уведомляет.
• send_reminders       — каждый час: напоминания за 24ч и 3ч до окончания.
• reconcile_payments   — каждые 10 мин: допрашивает статус «зависших» pending-платежей.
"""
from __future__ import annotations

from datetime import timedelta

from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.config import settings
from app.db.base import session_factory
from app.db.repositories import PaymentRepo, SubscriptionRepo, TextRepo, UserRepo, utcnow
from app.logger import get_logger
from app.services.platega import PlategaClient, normalize_status
from app.services.subscriptions import activate_subscription_for_payment

log = get_logger("scheduler")


async def expire_subscriptions(bot: Bot) -> None:
    async with session_factory() as session:
        subs = SubscriptionRepo(session)
        expired = await subs.expired_but_active()
        texts = TextRepo(session)
        template = await texts.get("subscription_expired")
        for sub in expired:
            await subs.revoke(sub)
            user = await UserRepo(session).get_by_id(sub.user_id)
            if user:
                try:
                    await bot.send_message(user.tg_id, template)
                except Exception as exc:  # noqa: BLE001
                    log.warning("expire notify ошибка %s: %s", user.tg_id, exc)
        await session.commit()
        if expired:
            log.info("Завершено подписок: %s", len(expired))


async def send_reminders(bot: Bot) -> None:
    async with session_factory() as session:
        subs = SubscriptionRepo(session)
        texts = TextRepo(session)
        template = await texts.get("reminder")
        users = UserRepo(session)

        # За 24 часа
        for sub in await subs.ending_within(hours=24):
            if sub.reminded_24h:
                continue
            user = await users.get_by_id(sub.user_id)
            if user:
                end = sub.end_at.strftime("%d.%m.%Y %H:%M") if sub.end_at else "-"
                try:
                    await bot.send_message(user.tg_id, template.format(end=end, hours=24))
                except Exception as exc:  # noqa: BLE001
                    log.warning("reminder24 ошибка %s: %s", user.tg_id, exc)
            sub.reminded_24h = True

        # За 3 часа
        for sub in await subs.ending_within(hours=3):
            if sub.reminded_3h:
                continue
            user = await users.get_by_id(sub.user_id)
            if user:
                end = sub.end_at.strftime("%d.%m.%Y %H:%M") if sub.end_at else "-"
                try:
                    await bot.send_message(user.tg_id, template.format(end=end, hours=3))
                except Exception as exc:  # noqa: BLE001
                    log.warning("reminder3 ошибка %s: %s", user.tg_id, exc)
            sub.reminded_3h = True

        await session.commit()


async def reconcile_payments(bot: Bot) -> None:
    """Страховка на случай потери вебхука: допрашиваем статус в Platega."""
    client = PlategaClient()
    async with session_factory() as session:
        payments = PaymentRepo(session)
        stale = await payments.stale_pending(older_than=timedelta(minutes=5))
        for payment in stale:
            if not payment.platega_payment_id:
                continue
            try:
                raw_status = await client.get_payment_status(payment.platega_payment_id)
            except Exception as exc:  # noqa: BLE001
                log.warning("reconcile: ошибка запроса %s: %s", payment.id, exc)
                continue
            status = normalize_status(raw_status)
            if status == "paid":
                await payments.mark_paid(payment)
                await activate_subscription_for_payment(session, bot, payment)
            elif status in ("failed", "refunded"):
                await payments.mark_failed(payment)
        await session.commit()


def setup_scheduler(bot: Bot) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone="UTC")
    scheduler.add_job(expire_subscriptions, "interval", hours=1, args=[bot], id="expire")
    scheduler.add_job(send_reminders, "interval", hours=1, args=[bot], id="reminders")
    scheduler.add_job(
        reconcile_payments, "interval", minutes=10, args=[bot], id="reconcile"
    )
    return scheduler
