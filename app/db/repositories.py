"""Репозитории — весь доступ к БД инкапсулирован здесь."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    AdminLog,
    BotText,
    Broadcast,
    MandatoryChannel,
    Payment,
    PaymentStatus,
    Subscription,
    SubscriptionStatus,
    SupportTicket,
    Tariff,
    TicketStatus,
    User,
    UserStore,
)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# --------------------------- Users ---------------------------
class UserRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_tg_id(self, tg_id: int) -> User | None:
        res = await self.session.execute(select(User).where(User.tg_id == tg_id))
        return res.scalar_one_or_none()

    async def get_by_id(self, user_id: int) -> User | None:
        return await self.session.get(User, user_id)

    async def get_or_create(
        self,
        tg_id: int,
        username: str | None,
        full_name: str | None,
        is_admin: bool = False,
    ) -> User:
        user = await self.get_by_tg_id(tg_id)
        if user is None:
            user = User(
                tg_id=tg_id,
                username=username,
                full_name=full_name,
                is_admin=is_admin,
            )
            self.session.add(user)
            await self.session.flush()
        else:
            changed = False
            if username != user.username:
                user.username = username
                changed = True
            if full_name != user.full_name:
                user.full_name = full_name
                changed = True
            if is_admin and not user.is_admin:
                user.is_admin = True
                changed = True
            if user.is_blocked_bot:
                user.is_blocked_bot = False
                changed = True
            if changed:
                await self.session.flush()
        return user

    async def set_agreed(self, user: User) -> None:
        now = utcnow()
        user.agreed_offer_at = user.agreed_offer_at or now
        user.agreed_privacy_at = user.agreed_privacy_at or now
        await self.session.flush()

    async def mark_blocked(self, user_id: int, blocked: bool = True) -> None:
        await self.session.execute(
            update(User).where(User.id == user_id).values(is_blocked_bot=blocked)
        )

    async def set_banned(self, user: User, banned: bool) -> None:
        user.is_banned = banned
        await self.session.flush()

    async def count(self) -> int:
        res = await self.session.execute(select(func.count(User.id)))
        return int(res.scalar_one())

    async def count_since(self, since: datetime) -> int:
        res = await self.session.execute(
            select(func.count(User.id)).where(User.first_seen >= since)
        )
        return int(res.scalar_one())

    async def count_banned(self) -> int:
        res = await self.session.execute(
            select(func.count(User.id)).where(User.is_banned.is_(True))
        )
        return int(res.scalar_one())

    async def all_tg_ids(self, only_not_blocked: bool = True) -> list[int]:
        stmt = select(User.tg_id)
        if only_not_blocked:
            stmt = stmt.where(User.is_blocked_bot.is_(False))
        res = await self.session.execute(stmt)
        return [row[0] for row in res.all()]


# --------------------------- Tariffs ---------------------------
class TariffRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_active(self) -> list[Tariff]:
        res = await self.session.execute(
            select(Tariff).where(Tariff.is_active.is_(True)).order_by(Tariff.sort_order, Tariff.id)
        )
        return list(res.scalars().all())

    async def list_all(self) -> list[Tariff]:
        res = await self.session.execute(select(Tariff).order_by(Tariff.sort_order, Tariff.id))
        return list(res.scalars().all())

    async def get(self, tariff_id: int) -> Tariff | None:
        return await self.session.get(Tariff, tariff_id)

    async def create(
        self, title: str, duration_days: int, price: Decimal, currency: str, sort_order: int = 0
    ) -> Tariff:
        tariff = Tariff(
            title=title,
            duration_days=duration_days,
            price=price,
            currency=currency,
            sort_order=sort_order,
        )
        self.session.add(tariff)
        await self.session.flush()
        return tariff

    async def set_active(self, tariff: Tariff, is_active: bool) -> None:
        tariff.is_active = is_active
        await self.session.flush()


# --------------------------- Subscriptions ---------------------------
class SubscriptionRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_active(self, user_id: int) -> Subscription | None:
        res = await self.session.execute(
            select(Subscription)
            .where(
                Subscription.user_id == user_id,
                Subscription.status == SubscriptionStatus.active,
            )
            .order_by(Subscription.end_at.desc())
        )
        return res.scalars().first()

    async def grant_or_extend(
        self, user_id: int, tariff_id: int | None, duration_days: int
    ) -> Subscription:
        """Выдать новую подписку или продлить текущую."""
        now = utcnow()
        active = await self.get_active(user_id)
        if active and active.end_at and active.end_at > now:
            active.end_at = active.end_at + timedelta(days=duration_days)
            active.reminded_24h = False
            active.reminded_3h = False
            if tariff_id is not None:
                active.tariff_id = tariff_id
            await self.session.flush()
            return active
        subscription = Subscription(
            user_id=user_id,
            tariff_id=tariff_id,
            status=SubscriptionStatus.active,
            start_at=now,
            end_at=now + timedelta(days=duration_days),
        )
        self.session.add(subscription)
        await self.session.flush()
        return subscription

    async def revoke(self, subscription: Subscription) -> None:
        subscription.status = SubscriptionStatus.expired
        await self.session.flush()

    async def count_active(self) -> int:
        res = await self.session.execute(
            select(func.count(Subscription.id)).where(
                Subscription.status == SubscriptionStatus.active
            )
        )
        return int(res.scalar_one())

    async def expired_but_active(self) -> list[Subscription]:
        now = utcnow()
        res = await self.session.execute(
            select(Subscription).where(
                Subscription.status == SubscriptionStatus.active,
                Subscription.end_at.is_not(None),
                Subscription.end_at < now,
            )
        )
        return list(res.scalars().all())

    async def ending_within(self, hours: int) -> list[Subscription]:
        now = utcnow()
        threshold = now + timedelta(hours=hours)
        res = await self.session.execute(
            select(Subscription).where(
                Subscription.status == SubscriptionStatus.active,
                Subscription.end_at.is_not(None),
                Subscription.end_at > now,
                Subscription.end_at <= threshold,
            )
        )
        return list(res.scalars().all())

    async def active_user_ids(self) -> list[int]:
        res = await self.session.execute(
            select(Subscription.user_id).where(
                Subscription.status == SubscriptionStatus.active
            )
        )
        return [row[0] for row in res.all()]


# --------------------------- Payments ---------------------------
class PaymentRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self, user_id: int, tariff_id: int, amount: Decimal, currency: str
    ) -> Payment:
        payment = Payment(
            user_id=user_id,
            tariff_id=tariff_id,
            amount=amount,
            currency=currency,
            status=PaymentStatus.created,
        )
        self.session.add(payment)
        await self.session.flush()
        return payment

    async def get(self, payment_id: int) -> Payment | None:
        return await self.session.get(Payment, payment_id)

    async def get_by_platega_id(self, platega_payment_id: str) -> Payment | None:
        res = await self.session.execute(
            select(Payment).where(Payment.platega_payment_id == platega_payment_id)
        )
        return res.scalar_one_or_none()

    async def set_platega_id(self, payment: Payment, platega_payment_id: str) -> None:
        payment.platega_payment_id = platega_payment_id
        payment.status = PaymentStatus.pending
        await self.session.flush()

    async def mark_paid(self, payment: Payment, raw_payload: str | None = None) -> None:
        payment.status = PaymentStatus.paid
        payment.paid_at = utcnow()
        if raw_payload is not None:
            payment.raw_webhook_payload = raw_payload
        await self.session.flush()

    async def mark_failed(self, payment: Payment, raw_payload: str | None = None) -> None:
        payment.status = PaymentStatus.failed
        if raw_payload is not None:
            payment.raw_webhook_payload = raw_payload
        await self.session.flush()

    async def last_for_user(self, user_id: int, limit: int = 5) -> list[Payment]:
        res = await self.session.execute(
            select(Payment)
            .where(Payment.user_id == user_id)
            .order_by(Payment.created_at.desc())
            .limit(limit)
        )
        return list(res.scalars().all())

    async def stale_pending(self, older_than_minutes: int = 5) -> list[Payment]:
        threshold = utcnow() - timedelta(minutes=older_than_minutes)
        res = await self.session.execute(
            select(Payment).where(
                Payment.status == PaymentStatus.pending,
                Payment.platega_payment_id.is_not(None),
                Payment.created_at < threshold,
            )
        )
        return list(res.scalars().all())

    async def revenue_since(self, since: datetime) -> Decimal:
        res = await self.session.execute(
            select(func.coalesce(func.sum(Payment.amount), 0)).where(
                Payment.status == PaymentStatus.paid,
                Payment.paid_at.is_not(None),
                Payment.paid_at >= since,
            )
        )
        return Decimal(str(res.scalar_one()))

    async def all_paid(self) -> list[Payment]:
        res = await self.session.execute(
            select(Payment)
            .where(Payment.status == PaymentStatus.paid)
            .order_by(Payment.paid_at.desc())
        )
        return list(res.scalars().all())


# --------------------------- Channels ---------------------------
class ChannelRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_active(self) -> list[MandatoryChannel]:
        res = await self.session.execute(
            select(MandatoryChannel).where(MandatoryChannel.is_active.is_(True))
        )
        return list(res.scalars().all())

    async def list_all(self) -> list[MandatoryChannel]:
        res = await self.session.execute(select(MandatoryChannel))
        return list(res.scalars().all())

    async def add(self, chat_id: int, username_or_link: str, title: str) -> MandatoryChannel:
        channel = MandatoryChannel(
            chat_id=chat_id, username_or_link=username_or_link, title=title
        )
        self.session.add(channel)
        await self.session.flush()
        return channel

    async def get(self, channel_id: int) -> MandatoryChannel | None:
        return await self.session.get(MandatoryChannel, channel_id)

    async def delete(self, channel: MandatoryChannel) -> None:
        await self.session.delete(channel)
        await self.session.flush()


# --------------------------- Support ---------------------------
class SupportRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, user_id: int, message: str) -> SupportTicket:
        ticket = SupportTicket(user_id=user_id, message=message)
        self.session.add(ticket)
        await self.session.flush()
        return ticket

    async def get(self, ticket_id: int) -> SupportTicket | None:
        return await self.session.get(SupportTicket, ticket_id)

    async def set_answered(self, ticket: SupportTicket, admin_id: int) -> None:
        ticket.status = TicketStatus.answered
        ticket.answered_by = admin_id
        await self.session.flush()


# --------------------------- Texts ---------------------------
class TextRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, key: str, default: str = "") -> str:
        obj = await self.session.get(BotText, key)
        return obj.value if obj else default

    async def set(self, key: str, value: str) -> None:
        obj = await self.session.get(BotText, key)
        if obj:
            obj.value = value
        else:
            self.session.add(BotText(key=key, value=value))
        await self.session.flush()

    async def all(self) -> dict[str, str]:
        res = await self.session.execute(select(BotText))
        return {row.key: row.value for row in res.scalars().all()}


# --------------------------- Admin logs ---------------------------
class AdminLogRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def log(
        self,
        admin_id: int,
        action: str,
        target_user_id: int | None = None,
        comment: str | None = None,
    ) -> None:
        self.session.add(
            AdminLog(
                admin_id=admin_id,
                action=action,
                target_user_id=target_user_id,
                comment=comment,
            )
        )
        await self.session.flush()


# --------------------------- YooMarket stores ---------------------------
class StoreRepo:
    """Привязанные магазины YooMarket (один на пользователя)."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_user(self, user_id: int) -> UserStore | None:
        res = await self.session.execute(
            select(UserStore).where(UserStore.user_id == user_id)
        )
        return res.scalar_one_or_none()

    async def upsert(
        self,
        user_id: int,
        api_key: str,
        base_url: str,
        shop_id: int | None,
        shop_title: str | None,
    ) -> UserStore:
        store = await self.get_by_user(user_id)
        if store is None:
            store = UserStore(
                user_id=user_id,
                api_key=api_key,
                base_url=base_url,
                shop_id=shop_id,
                shop_title=shop_title,
            )
            self.session.add(store)
        else:
            store.api_key = api_key
            store.base_url = base_url
            store.shop_id = shop_id
            store.shop_title = shop_title
            store.is_active = True
        await self.session.flush()
        return store

    async def delete(self, store: UserStore) -> None:
        await self.session.delete(store)
        await self.session.flush()

    async def count_active(self) -> int:
        res = await self.session.execute(
            select(func.count(UserStore.id)).where(UserStore.is_active.is_(True))
        )
        return int(res.scalar_one())
