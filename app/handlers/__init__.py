"""Регистрация всех роутеров."""
from __future__ import annotations

from aiogram import Dispatcher

from app.handlers import admin, payments, store, support, user


def register_handlers(dp: Dispatcher) -> None:
    # Порядок важен: FSM-роутеры (admin, support, store) раньше общих
    # обработчиков текста в user.
    dp.include_router(admin.router)
    dp.include_router(payments.router)
    dp.include_router(support.router)
    dp.include_router(store.router)
    dp.include_router(user.router)
