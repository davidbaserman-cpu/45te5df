# Telegram-бот подписок с оплатой через Platega

Бот на **aiogram 3.x** с платными подписками, обязательной подпиской на каналы,
админ-панелью, напоминаниями и приёмом платежей через [Platega](https://platega.io).

## Возможности

- 🔐 **Обязательная подписка на каналы** — доступ к боту только после подписки.
- 💳 **Подписки и тарифы** — гибко настраиваемые тарифы (срок/цена).
- 🧾 **Оплата через Platega** — создание счёта, вебхук с проверкой подписи,
  идемпотентностью и сверкой суммы.
- ⏰ **Напоминания** — за 24ч и 3ч до окончания, автоматическое завершение подписок.
- 📣 **Рассылки** — всем / активным / истёкшим.
- 🆘 **Поддержка** — тикеты с ответом админа через reply.
- ⚙️ **Админ-панель** — статистика, тарифы, каналы, пользователи,
  редактирование текстов, экспорт платежей в CSV.
- 📄 **Оферта и политика** — фиксация согласия перед оплатой.

## Стек

- Python 3.12, aiogram 3.x
- PostgreSQL + SQLAlchemy 2.0 (async, asyncpg) + Alembic
- Redis — FSM-хранилище и антифлуд
- APScheduler — фоновые задачи
- aiohttp — сервер вебхуков (Telegram + Platega)
- Docker / docker-compose + nginx

## Структура

```
app/
  config.py          — настройки (pydantic-settings)
  bot.py             — Bot, Dispatcher, middleware, роутеры
  main.py            — точка входа (webhook / polling)
  db/                — модели, репозитории, seed
  handlers/          — user, payments, support, admin
  keyboards/         — клавиатуры
  middlewares/       — сессия БД, антифлуд
  services/          — Platega, подписки, каналы, статистика
  scheduler/         — фоновые задачи
  web/               — вебхуки
migrations/          — Alembic
```

## Быстрый старт (Docker)

1. Скопируйте `.env.example` → `.env` и заполните значения:
   ```bash
   cp .env.example .env
   ```
   Обязательно: `BOT_TOKEN`, `ADMIN_IDS`, `PLATEGA_MERCHANT_ID`, `PLATEGA_SECRET`.
   Для production-вебхука: `BASE_WEBHOOK_URL=https://your-domain` и `WEBHOOK_SECRET`.
2. Запустите:
   ```bash
   docker compose up -d --build
   ```
3. Миграции применяются автоматически (`alembic upgrade head`) перед стартом бота.

## Локальный запуск (polling)

Если `BASE_WEBHOOK_URL` не задан, бот работает в режиме long-polling — удобно для разработки:

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# поднимите PostgreSQL и Redis локально, укажите DATABASE_URL / REDIS_URL в .env
alembic upgrade head
python -m app.main
```

## Настройка Platega

1. Зарегистрируйтесь в Platega, получите `MERCHANT_ID` и `SECRET`.
2. Укажите URL вебхука в личном кабинете Platega:
   `https://your-domain/webhook/platega`.
3. Вебхук проверяет подпись (HMAC-SHA256 по телу запроса) и сверяет сумму.
   Если вебхук потерян, планировщик каждые 10 минут допрашивает статус.

> ⚠️ Точные поля API Platega (названия параметров, заголовок подписи) могут отличаться —
> сверьтесь с актуальной документацией и при необходимости подравните `app/services/platega.py`
> и обработчик `app/web/webhooks.py`.

## Админ-панель

Откройте бот, команда `/admin` (только для ID из `ADMIN_IDS`). Доступно:
статистика, управление тарифами и каналами, поиск пользователей (выдача/отзыв
подписки, бан), рассылки, редактирование текстов, экспорт платежей.
