"""Хендлеры покупки подписки и создания платежа в Platega."""
from __future__ import annotations

from decimal import Decimal

from aiogram import F, Router
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.models import User
from app.db.repositories import PaymentRepo, TariffRepo, TextRepo, UserRepo
from app.keyboards.user import confirm_payment_keyboard, pay_link_keyboard
from app.logger import get_logger
from app.services.platega import PlategaClient, PlategaError

router = Router(name="payments")
log = get_logger("handlers.payments")


@router.callback_query(F.data.startswith("buy:"))
async def cb_buy(call: CallbackQuery, session: AsyncSession) -> None:
    tariff_id = int(call.data.split(":", 1)[1])
    tariff = await TariffRepo(session).get(tariff_id)
    if not tariff or not tariff.is_active:
        await call.answer("Тариф недоступен", show_alert=True)
        return
    texts = TextRepo(session)
    note = await texts.get("payment_before_agree")
    await call.message.answer(
        f"🗒 <b>{tariff.title}</b>\n"
        f"Срок: {tariff.duration_days} дн.\n"
        f"Цена: <b>{tariff.price:g} {tariff.currency}</b>\n\n"
        f"{note}",
        reply_markup=confirm_payment_keyboard(tariff.id),
    )
    await call.answer()


@router.callback_query(F.data.startswith("pay:"))
async def cb_pay(call: CallbackQuery, user: User, session: AsyncSession) -> None:
    tariff_id = int(call.data.split(":", 1)[1])
    tariff = await TariffRepo(session).get(tariff_id)
    if not tariff or not tariff.is_active:
        await call.answer("Тариф недоступен", show_alert=True)
        return

    # Фиксируем согласие с офертой и политикой.
    await UserRepo(session).set_agreed(user)

    payments = PaymentRepo(session)
    payment = await payments.create(
        user_id=user.id,
        tariff_id=tariff.id,
        amount=Decimal(str(tariff.price)),
        currency=tariff.currency,
    )

    me = await call.bot.me()
    return_url = "https://t.me/" + (me.username or "")
    client = PlategaClient()
    try:
        result = await client.create_payment(
            internal_payment_id=payment.id,
            amount=Decimal(str(tariff.price)),
            currency=tariff.currency,
            description=f"Подписка: {tariff.title}",
            return_url=return_url,
        )
    except PlategaError as exc:
        log.error("Ошибка создания платежа Platega: %s", exc)
        await payments.mark_failed(payment)
        await call.answer()
        await call.message.answer(
            "⚠️ Не удалось создать платёж. Попробуйте позже или обратитесь в поддержку."
        )
        return

    await payments.set_platega_id(payment, result.payment_id)
    await call.message.answer(
        "💳 Счёт создан. Нажмите кнопку ниже для оплаты.\n"
        "После оплаты доступ активируется автоматически.",
        reply_markup=pay_link_keyboard(result.payment_url),
    )
    await call.answer()
