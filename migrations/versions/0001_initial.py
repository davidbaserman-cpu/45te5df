"""initial schema

Revision ID: 0001
Revises:
Create Date: 2025-01-01 00:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tg_id", sa.BigInteger(), nullable=False),
        sa.Column("username", sa.String(length=64)),
        sa.Column("full_name", sa.String(length=255)),
        sa.Column("phone", sa.String(length=32)),
        sa.Column("first_seen", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("is_blocked_bot", sa.Boolean(), default=False),
        sa.Column("is_banned", sa.Boolean(), default=False),
        sa.Column("agreed_offer_at", sa.DateTime(timezone=True)),
        sa.Column("agreed_privacy_at", sa.DateTime(timezone=True)),
        sa.Column("is_admin", sa.Boolean(), default=False),
        sa.Column("referrer_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
    )
    op.create_index("ix_users_tg_id", "users", ["tg_id"], unique=True)

    op.create_table(
        "tariffs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("duration_days", sa.Integer(), nullable=False),
        sa.Column("price", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(length=8), default="RUB"),
        sa.Column("is_active", sa.Boolean(), default=True),
        sa.Column("sort_order", sa.Integer(), default=0),
    )

    subscription_status = sa.Enum(
        "active", "expired", "pending", name="subscription_status"
    )
    op.create_table(
        "subscriptions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE")),
        sa.Column("tariff_id", sa.Integer(), sa.ForeignKey("tariffs.id", ondelete="SET NULL")),
        sa.Column("status", subscription_status, server_default="pending"),
        sa.Column("start_at", sa.DateTime(timezone=True)),
        sa.Column("end_at", sa.DateTime(timezone=True)),
        sa.Column("auto_renew", sa.Boolean(), default=False),
        sa.Column("reminded_24h", sa.Boolean(), default=False),
        sa.Column("reminded_3h", sa.Boolean(), default=False),
    )
    op.create_index("ix_subscriptions_user_id", "subscriptions", ["user_id"])
    op.create_index("ix_subscriptions_status", "subscriptions", ["status"])
    op.create_index("ix_subscriptions_end_at", "subscriptions", ["end_at"])

    payment_status = sa.Enum(
        "created", "pending", "paid", "failed", "refunded", name="payment_status"
    )
    op.create_table(
        "payments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE")),
        sa.Column("tariff_id", sa.Integer(), sa.ForeignKey("tariffs.id", ondelete="SET NULL")),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(length=8), default="RUB"),
        sa.Column("platega_payment_id", sa.String(length=128)),
        sa.Column("status", payment_status, server_default="created"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("paid_at", sa.DateTime(timezone=True)),
        sa.Column("raw_webhook_payload", sa.Text()),
    )
    op.create_index("ix_payments_user_id", "payments", ["user_id"])
    op.create_index("ix_payments_status", "payments", ["status"])
    op.create_index(
        "ix_payments_platega_payment_id", "payments", ["platega_payment_id"], unique=True
    )

    op.create_table(
        "mandatory_channels",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("chat_id", sa.BigInteger(), nullable=False),
        sa.Column("username_or_link", sa.String(length=255), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), default=True),
    )

    broadcast_filter = sa.Enum("all", "active", "expired", name="broadcast_filter")
    op.create_table(
        "broadcasts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("media", sa.String(length=512)),
        sa.Column("filter", broadcast_filter, server_default="all"),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
        sa.Column("sent_count", sa.Integer(), default=0),
        sa.Column("failed_count", sa.Integer(), default=0),
    )

    ticket_status = sa.Enum("open", "answered", "closed", name="ticket_status")
    op.create_table(
        "support_tickets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE")),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("status", ticket_status, server_default="open"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("answered_by", sa.BigInteger()),
    )
    op.create_index("ix_support_tickets_user_id", "support_tickets", ["user_id"])

    op.create_table(
        "admin_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("admin_id", sa.BigInteger(), nullable=False),
        sa.Column("action", sa.String(length=255), nullable=False),
        sa.Column("target_user_id", sa.BigInteger()),
        sa.Column("comment", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "bot_texts",
        sa.Column("key", sa.String(length=64), primary_key=True),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "user_stores",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("api_key", sa.String(length=512), nullable=False),
        sa.Column(
            "base_url",
            sa.String(length=255),
            server_default="https://api.yoo.market/integration/v1",
        ),
        sa.Column("shop_id", sa.BigInteger()),
        sa.Column("shop_title", sa.String(length=255)),
        sa.Column("is_active", sa.Boolean(), default=True),
        sa.Column("linked_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index(
        "ix_user_stores_user_id", "user_stores", ["user_id"], unique=True
    )


def downgrade() -> None:
    op.drop_index("ix_user_stores_user_id", table_name="user_stores")
    op.drop_table("user_stores")
    op.drop_table("bot_texts")
    op.drop_table("admin_logs")
    op.drop_index("ix_support_tickets_user_id", table_name="support_tickets")
    op.drop_table("support_tickets")
    op.drop_table("broadcasts")
    op.drop_table("mandatory_channels")
    op.drop_index("ix_payments_platega_payment_id", table_name="payments")
    op.drop_index("ix_payments_status", table_name="payments")
    op.drop_index("ix_payments_user_id", table_name="payments")
    op.drop_table("payments")
    op.drop_index("ix_subscriptions_end_at", table_name="subscriptions")
    op.drop_index("ix_subscriptions_status", table_name="subscriptions")
    op.drop_index("ix_subscriptions_user_id", table_name="subscriptions")
    op.drop_table("subscriptions")
    op.drop_table("tariffs")
    op.drop_index("ix_users_tg_id", table_name="users")
    op.drop_table("users")
    for enum_name in (
        "subscription_status",
        "payment_status",
        "broadcast_filter",
        "ticket_status",
    ):
        sa.Enum(name=enum_name).drop(op.get_bind(), checkfirst=True)
