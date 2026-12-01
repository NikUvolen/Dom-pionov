# Дом пионов

Автоматизированная система семейного хозяйства: витрина покупателя и панель продавца, единый API, PostgreSQL и фоновые Telegram-уведомления. Требования: [ТЗ v2](docs/TZ_Dom_pionov_v2.md), взаимодействие исполнителей и API: [контракт](docs/implementation/contract.md).

## Запуск через Docker Compose

Нужны Docker Compose v2, доступ к registry и свободный порт 8080.

1. Скопируйте `.env.example` в `.env`. Задайте уникальный `SECRET_KEY` длиной минимум 32 символа и `POSTGRES_PASSWORD`. Не коммитьте `.env`.
2. Для локального HTTP задайте `COOKIE_SECURE=false`, `ALLOWED_ORIGINS=http://localhost:8080`. Для публичного запуска нужны HTTPS, `COOKIE_SECURE=true` и ваш origin. Nginx по умолчанию доступен только на localhost; TLS завершается на внешнем reverse proxy.
3. `docker compose up --build -d`. Отдельный одноразовый сервис `migrate` завершает миграции перед запуском API и worker. Данные PostgreSQL, Redis и фото остаются в volumes при перезапуске. Не используйте `docker compose down -v` для действующей системы.
4. Создайте продавца: `docker compose exec api uv run --frozen python -m backend.app.cli +79123456789 "Имя владельца"`. Номер замените своим, пароль вводится скрыто по запросу.
5. Откройте http://localhost:8080. Swagger: http://localhost:8080/api/docs (если включён в приложении); локально API также можно запустить на 8000.

Справочники изначально пустые. Реальные сорта, цены, фотографии, участки, кусты, материалы и срезку вносит продавец. Прототипы в `docs/dom_pionov_prototype/` и `docs/dom_pionov_report_prototype/` — визуальные референсы с демонстрационными значениями; их числа не импортируются как реальные данные.

## Локальная разработка

Python 3.14 (существующий `pyproject.toml` и lockfile), uv, Node.js 24+, PostgreSQL и Redis.

```bash
uv sync --frozen
# Сначала установите DATABASE_URL, SECRET_KEY, COOKIE_SECURE=false и ALLOWED_ORIGINS
uv run alembic -c backend/alembic.ini upgrade head
uv run uvicorn backend.app.main:app --reload --port 8000
```

В другом терминале:

```bash
cd frontend
npm ci
npm run dev
```

Vite проксирует `/api` на `localhost:8000`. Для cookies используйте один и тот же host (не смешивайте localhost и 127.0.0.1).

```bash
uv run pytest backend/tests
uv run ruff check backend
uv run ruff format --check backend
cd frontend
npm test
npm run type-check
npm run build
```

Ожидаемые результаты и доказательства проверок фиксируются в `docs/implementation/*-report.md`. Успешные модульные тесты отдельно от сквозного запуска и проверки внешнего Telegram.

## Хранение и восстановление

```bash
scripts/backup.sh /absolute/path/to/new-backup-directory
scripts/restore.sh /absolute/path/to/backup-directory restore_audit
```

Backup сохраняет PostgreSQL dump и приватные фото. Restore создаёт отдельную БД с префиксом `restore_` и извлекает фото отдельно: работающая БД не перезаписывается. Проверяйте суммы, заказы, резерв и доступ к фото перед переключением. Храните копии вне сервера с ограниченным доступом. Скрипты не заменяют регулярную проверку восстановления.

## Перед публичным запуском

Нужны реальные данные хозяйства, домен/HTTPS, согласованное место самовывоза, политика возврата и проверка выбранной процедуры подтверждения телефона. Для Telegram задайте токен бота и webhook secret через окружение, настройте webhook на HTTPS; без токена нельзя проверить реальную доставку. Неоплаченный заказ и ожидающее outbox-событие не являются подтверждением платежа или отправки сообщения.

Recovery outbox запускайте раз в минуту через cron: `* * * * * /path/to/dom_pionov/scripts/maintenance.sh`. Дополнительно предусмотрен профиль `docker compose --profile scheduler up -d beat` для окружений без cron; используйте один способ. RAM/CPU в Compose — стартовые бюджеты ТЗ, а не замеры производительности на целевом сервере.

Для отдельной учебной демонстрации создайте **пустую PostgreSQL БД с суффиксом `_demo`**, примените к ней миграции и запустите `PYTHONPATH=. DEMO_DATABASE_URL=... DEMO_SELLER_PASSWORD=... uv run python scripts/seed_demo.py`. Скрипт откажется работать с действующей или непустой БД. Все записи обозначены как демонстрационные, телефон продавца в них `+79990000001`; пароль задаётся переменной окружения и не печатается. Не используйте демонстрационные значения как сведения о хозяйстве.

Руководство покупателя и продавца: [docs/user-guide.md](docs/user-guide.md). Для dev Telegram polling (без активного webhook): `uv run python -m backend.app.extensions.polling`. Бот поддерживает `/catalog`, `/orders`, `/buy`, `/ready`, `/taxi` и `/confirm`; перед реальной эксплуатацией настройте bot token, webhook secret и согласованный адресат уведомлений продавца. Production использует webhook и outbox worker, а не отдельный polling-контейнер.

Последняя интеграционная проверка: 93 backend-теста (с настоящей PostgreSQL) и 44 frontend-теста, сборка/type-check, Ruff/mypy, браузерные сценарии заказа/замены состава/ручного заказа/CSV, локальное восстановление и PDF. Точные границы и отступления tests-first: [журнал проверок](docs/implementation/verification.md). Это не замеры на целевом сервере и не подтверждение отправки настоящего Telegram.

Для восстановления доступа **продавца через доверенную консоль**: `docker compose exec api uv run --frozen python -m backend.app.cli +79123456789 --reset-password`. Команда запрашивает основание и пароль без отображения, отзывает сессии/ссылки и пишет аудит. Покупатели используют «Восстановление доступа» через ранее подтверждённый Telegram; секрет одноразовой ссылки передаётся в URL fragment.
