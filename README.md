# User Wallet API

REST API для работы с балансом кошельков пользователей.

Python 3.12, FastAPI, SQLAlchemy 2.0 (async), asyncpg, PostgreSQL 17, Alembic, Docker Compose.

## Запуск

```bash
docker compose up --build
```

`.env` не нужен — все переменные имеют рабочие значения по умолчанию, миграции применяются при
старте контейнера.

* API — http://localhost:8000
* Swagger UI — http://localhost:8000/docs

```bash
WALLET=$(curl -s -X POST http://localhost:8000/api/v1/wallets | python3 -c 'import json,sys; print(json.load(sys.stdin)["wallet_id"])')

curl -X POST "http://localhost:8000/api/v1/wallets/$WALLET/operation" \
     -H 'Content-Type: application/json' \
     -d '{"operation_type": "DEPOSIT", "amount": 1000}'

curl "http://localhost:8000/api/v1/wallets/$WALLET"
```

Остальные команды — в `Makefile` (`make help`).

## Эндпоинты

**`POST /api/v1/wallets/{WALLET_UUID}/operation`**

```json
{ "operation_type": "DEPOSIT", "amount": 1000 }
```

```json
{
  "operation_id": "bb89a7eb-47c4-4f7c-b892-ad3a35660bae",
  "wallet_id": "75ef554e-b482-4d74-b07a-c803c87520f7",
  "operation_type": "DEPOSIT",
  "amount": 1000,
  "balance": 1000,
  "created_at": "2026-07-30T14:40:11.526025Z"
}
```

`operation_type` — `DEPOSIT` или `WITHDRAW`, `balance` — баланс после операции (чтобы не делать
второй запрос).

**`GET /api/v1/wallets/{WALLET_UUID}`**

```json
{
  "wallet_id": "75ef554e-b482-4d74-b07a-c803c87520f7",
  "balance": 750,
  "created_at": "2026-07-30T14:40:11.497183Z",
  "updated_at": "2026-07-30T14:40:11.549819Z"
}
```

Кроме требований задания есть `POST /api/v1/wallets` — создать кошелёк (иначе неоткуда взять
`WALLET_UUID`), а также `GET /health/live` и `GET /health/ready` для проб.

### Ошибки

Один формат на все ошибки, `code` стабилен:

```json
{
  "error": {
    "code": "INSUFFICIENT_FUNDS",
    "message": "Insufficient funds for the requested withdrawal.",
    "details": { "wallet_id": "75ef...", "balance": 750, "requested": 99999 }
  }
}
```

| HTTP | `code` | Когда |
|---|---|---|
| 404 | `WALLET_NOT_FOUND` | кошелька с таким UUID нет |
| 409 | `INSUFFICIENT_FUNDS` | списание больше баланса |
| 422 | `VALIDATION_ERROR` | некорректный UUID или тело запроса |
| 503 | `DATABASE_UNAVAILABLE` | нет связи с БД (readiness-проба) |
| 500 | `INTERNAL_ERROR` | непредвиденная ошибка, детали только в логе |

Недостаток средств — `409`, а не `422`: запрос корректен, конфликт с текущим состоянием кошелька, и
позже такой же запрос может пройти.

## Конкурентность

Баланс меняется одним условным `UPDATE` (`app/repositories/wallet.py`):

```sql
UPDATE wallets
   SET balance = balance + :delta,
       updated_at = now()
 WHERE id = :wallet_id
   AND balance + :delta >= 0
RETURNING balance;
```

Новое значение считает сама БД из текущей строки, поэтому потерянных обновлений нет — в отличие от
`SELECT balance` → расчёт в Python → `UPDATE`, где два параллельных пополнения затирают друг друга.
Проверка на овердрафт тоже атомарна: при READ COMMITTED заблокированный писатель после снятия
row lock заново вычисляет условие `WHERE` по закоммиченным данным, а не по устаревшему снапшоту.
Плюс один round-trip вместо двух и более короткая блокировка строки.

Если `UPDATE` не затронул строк, причин две — кошелька нет или не хватило средств. Сервис читает
строку, чтобы вернуть `404`, а не ошибочный `409`.

`SELECT ... FOR UPDATE` тоже корректен, но это два запроса и блокировка на всё время расчёта; здесь
всё решается одним предикатом. Оптимистические блокировки при конкуренции за один кошелёк выродятся
в цикл повторов там, где row lock просто выстраивает запросы в очередь.

Дополнительно: `CHECK (balance >= 0)` в схеме, журнал операций пишется в той же транзакции, что и
изменение баланса, а `DB_COMMAND_TIMEOUT` не даёт зависшему запросу держать блокировку. Транзакция
состоит из одного `UPDATE` по одной строке, так что deadlock'ов тут быть не может.

Проверка — `tests/test_concurrency.py`: баланс 100, 40 одновременных списаний по 10 → ровно 10
успешных, 30 отказов, баланс 0. Если заменить атомарный `UPDATE` на read-modify-write, 50
параллельных пополнений по 10 дают 100 вместо 1000 и все тесты этого файла падают, остальные —
нет. На контейнере под HTTP-нагрузкой: 200 списаний по 10 при балансе 500 → 50 успешных, баланс 0.

## Суммы

Хранятся и передаются целыми числами в минимальных единицах (копейки), колонка `BIGINT`. Плавающая
точка для денег не годится, а `NUMERIC`/`Decimal` добавляет вопросы сериализации и округления на
каждом слое.

Валидация: строго целое (`10.0`, `"1000"`, `10.5` отклоняются), от 1 до 10^12, лишние поля в теле
запроса запрещены.

## Структура

```
app/
├── api/
│   ├── deps.py                  # зависимости FastAPI
│   ├── errors.py                # обработчики исключений
│   ├── health.py                # liveness / readiness
│   └── v1/endpoints/wallets.py  # HTTP-слой
├── core/config.py               # настройки из окружения
├── db/                          # engine, пул, DeclarativeBase
├── models/                      # wallets, operations
├── repositories/wallet.py       # SQL
├── schemas/wallet.py            # контракты запросов и ответов
├── services/wallet.py           # бизнес-логика, границы транзакции
├── exceptions.py                # доменные ошибки
└── main.py
migrations/                      # Alembic
tests/
docker/                          # entrypoint, init-скрипты БД
```

Эндпоинт не знает про SQL, репозиторий — про HTTP, транзакцией владеет сервис. Доменные исключения
несут HTTP-код, поэтому обработка ошибок описана один раз.

Каждая успешная операция пишется в `operations` (тип, сумма, баланс после, время) — без журнала
нельзя ответить, откуда взялся баланс. Эндпоинта для чтения истории нет: в задании его не было,
данные и индекс `(wallet_id, created_at)` для него уже есть.

## Тесты

39 тестов, покрытие `app/` — 100%.

```bash
make test                        # в контейнере, против БД из compose
docker compose run --rm tests
```

Локально (нужен `docker compose up -d db`):

```bash
uv sync
DATABASE_URL=postgresql+asyncpg://wallet:wallet@localhost:5432/wallet_test uv run pytest
```

| Файл | Что проверяет |
|---|---|
| `test_wallets.py` | создание кошелька, чтение баланса, `404`, `422` на битый UUID |
| `test_operations.py` | пополнение, списание, серии операций, списание в ноль, отказ при недостатке средств, 12 вариантов некорректного тела, запись в журнал |
| `test_concurrency.py` | параллельные пополнения и списания, конкуренция за недостаточный баланс, смешанная нагрузка, сходимость журнала с балансом |
| `test_errors.py` | `500` без утечки внутренностей, `503` при недоступной БД, освобождение пула |
| `test_health.py` | пробы |

Тесты идут против реального PostgreSQL (отдельная база `wallet_test`, создаётся init-скриптом
контейнера) — SQLite не покажет поведение row lock'ов. Схема в тестах поднимается миграциями, а не
`create_all`, так что заодно проверяется, что миграции дают ожидаемую кодом схему.

## Разработка

```bash
make lint       # ruff check + ruff format --check (PEP8)
make typecheck  # mypy --strict
make migrate    # alembic upgrade head в контейнере
make revision m="..."
```

`alembic check` в CI падает при расхождении моделей и миграций. Цикл `downgrade base` →
`upgrade head` рабочий: ENUM-тип в миграции удаляется явно, иначе повторный `upgrade` падает на
`type "operation_type" already exists`.

GitHub Actions прогоняет линтеры и mypy, миграции и тесты с покрытием на сервисном PostgreSQL,
сборку compose со smoke-тестом эндпоинтов и запуском тестов в контейнере.

## Инфраструктура

* Multi-stage сборка, зависимости из `uv.lock` (`--frozen`); в финальном образе только venv и код.
* Приложение работает не под root.
* Стадия `test` — тот же runtime-образ плюс dev-зависимости и тесты.
* `api` ждёт `db` по `service_healthy` (`pg_isready`), healthcheck контейнера проверяет readiness.
* `docker/entrypoint.sh` перед uvicorn выполняет `alembic upgrade head`. Для мультиреплик это нужно
  вынести в отдельную job, чтобы миграции запускала одна реплика; отключается `RUN_MIGRATIONS=0`.
* Конфигурация только через переменные окружения, см. `.env.example`. Пароль БД по умолчанию годится
  только для локального запуска.

## Не реализовано

* Аутентификация и авторизация — сейчас любой может изменить любой кошелёк.
* Идемпотентность операций: при таймауте клиент не может безопасно повторить запрос. Нужен
  `Idempotency-Key` с уникальным индексом по журналу операций.
* Переводы между кошельками — потребуют блокировки двух строк в одном порядке (по возрастанию UUID).
* Чтение истории операций с пагинацией.
* Метрики, трейсинг, JSON-логи с correlation-id; сейчас логи текстовые в stdout.
