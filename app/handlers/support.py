"""Поддержка.

Теперь кнопка «🆘 Поддержка» — это прямая ссылка на оператора
(обрабатывается в handlers/user.py через support_url из настроек).

Роутер оставлен пустым для совместимости с register_handlers().
"""
from __future__ import annotations

from aiogram import Router

router = Router(name="support")
