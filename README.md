# MathFlow Deadline Bot

Простой Telegram-бот для дедлайнов: админ ставит дедлайны в личке с ботом, бот каждый день напоминает о них в групповом чате и в момент окончания пишет, что дедлайн кончился. Наказание за несдачу придумывает модель через OpenCode Go.

## Что умеет

- В личке с ботом (только для `ADMIN_IDS`):
  - `/new` — создать дедлайн: название → дата и время `ДД.ММ.ГГГГ ЧЧ:ММ`. Бот вызывает OpenCode Go, генерирует наказание и сохраняет дедлайн.
  - `/deadlines` — список активных дедлайнов с оставшимся временем и наказанием, с кнопками удаления (команда работает и в групповом чате; удалять дедлайны там может только админ).
  - `/cancel` — отменить ввод.
- Можно создать несколько активных дедлайнов.
- В групповом чате (`GROUP_CHAT_ID`):
  - уведомление о новом дедлайне сразу после его создания в ЛС;
  - `/deadlines` — любой участник может посмотреть активные дедлайны (если бот не получает команду без упоминания, отправь `/deadlines@имя_бота`);
  - ежедневное напоминание в `REMINDER_HOUR:REMINDER_MINUTE` по всем активным дедлайнам (срок, сколько осталось, наказание);
  - в момент окончания дедлайна — сообщение «⌛ Дедлайн «…» кончился!» с наказанием (отправляется один раз).
- Наказание генерируется один раз при создании дедлайна и затем показывается при создании, в ежедневных напоминаниях и в финальном сообщении.
- Если OpenCode Go недоступен или ключ не задан, бот использует запасное наказание и продолжает работать.

## Стек

- Python 3.12+
- Aiogram 3
- APScheduler
- JSON-файл для хранения дедлайнов
- Docker Compose

## Быстрый запуск (Docker)

1. Создай `.env`:

```bash
cp .env.example .env
```

2. Заполни `.env`:

```env
BOT_TOKEN=токен_от_BotFather
GROUP_CHAT_ID=-1001234567890
ADMIN_IDS=123456789
OPENCODE_API_KEY=oc_sk_...
```

- `GROUP_CHAT_ID` — ID группового чата, куда бот будет писать. Бота нужно добавить в этот чат и дать право отправлять сообщения.
- `ADMIN_IDS` — твой Telegram user id (можно несколько через запятую). Узнать можно, например, через @userinfobot. ID группы — через @getidsbot или из логов.
- `OPENCODE_API_KEY` — ключ OpenCode Go (Console API key). Модель задаётся `OPENCODE_MODEL` (по умолчанию `deepseek-v4.1-flash`).

3. Запусти:

```bash
docker compose up --build -d
docker compose logs -f bot
```

Дедлайны хранятся в JSON-файле `data/deadlines.json` (в Docker — в volume `botdata`).

## Локальный запуск (без Docker)

1. Установи зависимости и запусти:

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
- `GROUP_CHAT_ID` — ID группового чата для напоминаний и уведомлений
- `ADMIN_IDS` — Telegram user id админов через запятую
- `OPENCODE_API_KEY` — ключ OpenCode Go для генерации наказаний
- `OPENCODE_MODEL` — модель OpenCode Go (по умолчанию `deepseek-v4.1-flash`)
- `OPENCODE_API_URL` — URL API (по умолчанию `https://opencode.ai/inference/go/openai/v1/chat/completions`)
- `REMINDER_HOUR`, `REMINDER_MINUTE` — время ежедневного напоминания (по умолчанию `12:00`)
- `TZ` — таймзона (по умолчанию `Europe/Moscow`)
- `DATA_FILE` — путь к JSON-файлу с дедлайнами (по умолчанию `data/deadlines.json`)
- `LOG_LEVEL` — уровень логов

## Тесты

```bash
pip install pytest
pytest
```
