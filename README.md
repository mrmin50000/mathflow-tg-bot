# MathFlow TG Bot

Telegram-бот для трекинга решения задач по математике: дедлайны, дневная норма, статусы задач, темы ошибок и напоминания.

## MVP-фичи

- Онбординг: название учебника, диапазон задач, дедлайн, учебные дни (с проверкой, что до дедлайна есть учебные дни).
- Автоматический расчёт дневной квоты.
- Ежедневная карточка (утро) и напоминание (вечер) через APScheduler.
- Отчёт по задачам: `✅ сам / 📖 разобрал / ❌ ошибка / ⏭ пропуск`.
- Темы ошибок/разборов для «карты пробелов».
- Красная зона: ошибки и разборы возвращаются через 2 дня, пропуски — в ближайший выходной; в `/review` и недельной сводке можно закрыть долг кнопкой.
- Статистика и карта пробелов (доступны и после завершения трекера).
- Серия считается по учебным дням (выходные не сбрасывают стрик; день из одних пропусков не продлевает).
- «Паника»: при 3+ днях без активности норма пересчитывается, предлагаются кнопки «Сдвинуть график» / «Учиться каждый день».

## Стек

- Python 3.12+
- Aiogram 3
- PostgreSQL + SQLAlchemy (async) + asyncpg
- APScheduler
- Docker Compose

## Быстрый запуск (Docker)

1. Создай `.env`:

```bash
cp .env.example .env
```

2. Укажи токен бота и пароль БД в `.env`:

```env
BOT_TOKEN=твой_токен_от_BotFather
POSTGRES_PASSWORD=свой_сложный_пароль
TZ=Europe/Moscow
```

3. Запусти:

```bash
docker compose up --build -d
docker compose logs -f bot
```

При старте контейнер применяет миграции Alembic (`alembic upgrade head`) и запускает polling.
`DATABASE_URL` для контейнера собирается в `docker-compose.yml` из `POSTGRES_USER/POSTGRES_PASSWORD/POSTGRES_DB`.

## Локальный запуск (без Docker)

1. Подними PostgreSQL и создай БД.
2. Скопируй `.env.example` в `.env` и поправь `DATABASE_URL`.
3. Установи зависимости и запусти:

```bash
uv sync
uv run python -m mathflow
```

Или через pip:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
python -m mathflow
```

## Переменные окружения

- `BOT_TOKEN` — токен Telegram-бота (обязательно)
- `POSTGRES_PASSWORD` — пароль пользователя Postgres в docker compose (обязательно поменять на свой)
- `POSTGRES_DB`, `POSTGRES_USER` — имя БД/пользователя (по умолчанию `mathflow`)
- `DATABASE_URL` — строка подключения SQLAlchemy async; нужна для локального запуска без Docker (в compose собирается автоматически)
- `TZ` — таймзона планировщика и дат (по умолчанию `Europe/Moscow`)
- `LOG_LEVEL` — уровень логов

## Команды/кнопки

- `/start` — запуск и меню
- `/new` — создать трекер
- `/today` — карточка на сегодня
- `/stats` — статистика
- `/review` — задачи/темы для повторения
- `/help` — справка

## Примечания

- Миграции Alembic лежат в `alembic/versions/`; в Docker они применяются автоматически при старте.
- По умолчанию используется таймзона `Europe/Moscow`.
- Бэкапы: данные лежат в volume `pgdata`, делай `pg_dump` по cron на хосте.

## Тесты

```bash
pip install pytest
pytest
```
