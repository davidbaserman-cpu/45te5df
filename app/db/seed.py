"""Начальное наполнение БД: тексты по умолчанию, админы, базовые тарифы."""
from __future__ import annotations

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.models import BotText, Tariff, User
from app.db.repositories import TariffRepo, TextRepo
from app.logger import get_logger
from app.texts_default import DEFAULT_TEXTS

log = get_logger("seed")


async def seed_texts(session: AsyncSession) -> None:
    repo = TextRepo(session)
    existing = await repo.all()
    for key, value in DEFAULT_TEXTS.items():
        if key not in existing:
            await repo.set(key, value)
    await session.commit()


async def seed_admins(session: AsyncSession) -> None:
    if not settings.admin_ids:
        return
    for tg_id in settings.admin_ids:
        res = await session.execute(select(User).where(User.tg_id == tg_id))
        user = res.scalar_one_or_none()
        if user is None:
            user = User(tg_id=tg_id, is_admin=True)
            session.add(user)
        else:
            user.is_admin = True
    await session.commit()


async def seed_default_tariffs(session: AsyncSession) -> None:
    repo = TariffRepo(session)
    existing = await repo.list_all()
    if existing:
        return
    defaults = [
        ("📆 1 месяц", 30, Decimal("299")),
        ("📆 3 месяца", 90, Decimal("799")),
        ("📆 1 год", 365, Decimal("2490")),
    ]
    for i, (title, days, price) in enumerate(defaults):
        await repo.create(
            title=title,
            duration_days=days,
            price=price,
            currency=settings.default_currency,
            sort_order=i,
        )
    await session.commit()
    log.info("Созданы тарифы по умолчанию")


async def run_seed(session: AsyncSession) -> None:
    await seed_texts(session)
    await seed_admins(session)
    await seed_default_tariffs(session)
