# Payment Service

## Engineering overview (English)

Technical assignment for integrating with a payment provider simulator. A durable dispatch intent separates API submission from provider I/O; provider receipts determine the final state. The implementation uses row locks, a lease and repeated idempotency keys for retries. No real payments or production reliability claims.

**Review:** [dispatch logic](operations/services/dispatch.py), [receipt processing](operations/services/receipts.py), [provider client](operations/provider.py). The simulator is an external Compose image; the repository documents manual end-to-end checks rather than an automated test suite.

```mermaid
flowchart LR
    Client --> API[DRF API]
    API --> DB[(PostgreSQL / dispatch intent)]
    DB --> Worker[Worker]
    Worker --> Provider[Provider simulator]
    Provider --> Receipt[Receipt endpoint]
    Receipt --> DB
```

---

Устойчивый платёжный сервис на Django, который отправляет операции внешнему
провайдеру и определяет финальный результат только по callback-квитанции.

Сервис защищён от повторных и конкурентных `submit`, повторно использует один
`Idempotency-Key` после сетевых ошибок и продолжает незавершённую обработку после
перезапуска.

## Стек

- Python 3.14
- Django 6 и Django REST Framework
- PostgreSQL 17
- HTTPX
- Gunicorn
- Docker Compose

## Архитектура

Compose запускает четыре сервиса:

- `candidate-service` — HTTP API на порту `8080`;
- `payment-worker` — фоновая отправка сохранённых намерений;
- `db` — PostgreSQL с постоянным volume;
- `provider-simulator` — симулятор провайдера на порту `8081`.

Первый `submit` одной транзакцией переводит операцию в `PROCESSING`, создаёт
`DispatchIntent` и записывает событие. Worker забирает намерение через
`SELECT FOR UPDATE SKIP LOCKED`, вызывает провайдера без долгой транзакции и
повторяет временные ошибки с тем же ключом идемпотентности. Только
`POST /receipts` устанавливает `COMPLETED` или `REJECTED`.

## Запуск

Создайте локальный файл окружения:

```bash
cp .env.example .env
```

При необходимости замените значения `POSTGRES_PASSWORD` и
`DJANGO_SECRET_KEY` в `.env`.

Соберите и запустите решение:

```bash
docker compose up --build
```

Проверка готовности:

```bash
curl http://localhost:8080/health
```

Ожидаемый ответ:

```json
{ "status": "ok" }
```

## Полный сквозной сценарий

Создание операции:

```bash
curl -i -X POST http://localhost:8080/operations \
  -H 'Content-Type: application/json' \
  -d '{
    "operationId": "operation-123",
    "amount": "1000.00",
    "currency": "RUB",
    "description": "Оплата заказа"
  }'
```

Ожидаемый статус — `201 Created`.

Надёжная постановка платежа на отправку:

```bash
curl -i -X POST http://localhost:8080/operations/operation-123/submit
```

Первый запрос возвращает `202 Accepted`, повторные — `200 OK` с текущим
состоянием. Worker автоматически вызовет симулятор, после чего тот отправит
callback-квитанцию.

Проверка текущего состояния:

```bash
curl http://localhost:8080/operations/operation-123
```

Через короткое время статус станет `COMPLETED` или `REJECTED`:

```json
{
  "operationId": "operation-123",
  "amount": "1000.00",
  "currency": "RUB",
  "description": "Оплата заказа",
  "status": "COMPLETED",
  "providerPaymentId": "4fc795f4-0279-4d77-a60c-6842e9361cc1"
}
```

История переходов:

```bash
curl http://localhost:8080/operations/operation-123/events
```

## Проверка повторного submit

Выполните несколько запросов одновременно:

```bash
seq 10 | xargs -I{} -P10 \
  curl -s -o /dev/null -w '%{http_code}\n' \
  -X POST http://localhost:8080/operations/operation-123/submit
```

Повторные запросы не создают новое намерение или новый платёж провайдера.

## Проверка восстановления

Остановите API и worker во время обработки:

```bash
docker compose stop candidate-service payment-worker
```

Запустите их снова:

```bash
docker compose start candidate-service payment-worker
```

Незавершённые намерения остаются в PostgreSQL и автоматически подбираются
worker-ом с прежним `Idempotency-Key`.

## Полезные команды

Посмотреть состояние контейнеров:

```bash
docker compose ps
```

Посмотреть журналы:

```bash
docker compose logs -f candidate-service payment-worker provider-simulator
```

Остановить сервисы, сохранив данные:

```bash
docker compose down
```

Полностью удалить сервисы и данные PostgreSQL:

```bash
docker compose down -v
```

## API

| Метод  | Маршрут                   | Успешный статус |
| ------ | ------------------------- | --------------- |
| `GET`  | `/health`                 | `200`           |
| `POST` | `/operations`             | `201`           |
| `POST` | `/operations/{id}/submit` | `202` или `200` |
| `POST` | `/receipts`               | `204`           |
| `GET`  | `/operations/{id}`        | `200`           |
| `GET`  | `/operations/{id}/events` | `200`           |
