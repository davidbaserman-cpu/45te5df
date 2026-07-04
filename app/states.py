"""FSM-состояния."""
from __future__ import annotations

from aiogram.fsm.state import State, StatesGroup


class SupportState(StatesGroup):
    waiting_message = State()


class StoreBind(StatesGroup):
    """Привязка магазина YooMarket после оплаты."""

    waiting_api_key = State()


class AdminReply(StatesGroup):
    waiting_reply = State()


class AdminTariff(StatesGroup):
    title = State()
    duration = State()
    price = State()


class AdminChannel(StatesGroup):
    chat_id = State()
    link = State()
    title = State()


class AdminBroadcast(StatesGroup):
    text = State()
    confirm = State()


class AdminUserSearch(StatesGroup):
    query = State()


class AdminText(StatesGroup):
    waiting_value = State()
