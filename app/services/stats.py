"""Агрегация статистики для админ-панели."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.repositories import (
    PaymentRepo,
    StoreRepo,
    SubscriptionRepo,
    UserRepo,
    utcnow,
)


@dataclass(slots=True)
class Stats:
    total_users: int
    new_users_today: int
    banned_users: int
    active_subscriptions: int
    bound_stores: int
    revenue_today: Decimal
    revenue_week: Decimal
    revenue_month: Decimal


async def collect_stats(session: AsyncSession) -> Stats:
    users = UserRepo(session)
    subs = SubscriptionRepo(session)
    payments = PaymentRepo(session)
    stores = StoreRepo(session)
    now = utcnow()
    return Stats(
        total_users=await users.count(),
        new_users_today=await users.count_since(now - timedelta(days=1)),
        banned_users=await users.count_banned(),
        active_subscriptions=await subs.count_active(),
        bound_stores=await stores.count_active(),
        revenue_today=await payments.revenue_since(now - timedelta(days=1)),
        revenue_week=await payments.revenue_since(now - timedelta(days=7)),
        revenue_month=await payments.revenue_since(now - timedelta(days=30)),
    )
