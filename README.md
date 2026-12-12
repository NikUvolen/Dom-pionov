# Дом пионов

Информационная система киоска по продаже пионов. Витрина и панель владельца работают с одной базой PostgreSQL. В браузере используются Vue, Three.js и ECharts, на сервере — Python 3.14, FastAPI и SQLAlchemy.

[Руководство пользователя](docs/user-guide.md) · [Правила учёта](docs/kiosk.md)

## Границы данных

Схема киоска предназначена для **новой пустой базы**. В ней 21 отношение в схеме public. История версий схемы хранится отдельно в migration_meta. Прежняя база и старые тома остаются независимыми. Не направляйте на них команду создания схемы. Старое ТЗ и прототипы в docs сохранены как исходные материалы.

## Локальный запуск без контейнеров

Нужны uv, Node.js 24 или новее и доступ к PostgreSQL 18. Ниже приведён пример для нового локального кластера с доступом текущего пользователя. Если база уже заполнена, пропустите её создание и начальное заполнение. В корне проекта выполните команды для сервера.

```bash
uv sync --frozen
createdb -h 127.0.0.1 pionov_demo
export DATABASE_URL="postgresql+psycopg://$USER@127.0.0.1/pionov_demo"
export COOKIE_SECURE=false ALLOWED_ORIGINS=http://127.0.0.1:5179
export TELEGRAM_POLLING=false TELEGRAM_NOTIFICATIONS=false
export PRIVATE_MEDIA_DIR="$PWD/.runtime/kiosk/media"
uv run alembic -c backend/alembic.ini upgrade head
uv run python -m scripts.seed_demo
uv run uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Перед заполнением задайте в окружении DEMO_SELLER_PASSWORD длиной от 10 символов. Учебный владелец входит по номеру +79990000001. Скрипт допускает только пустую базу с окончанием имени _demo. Он создаёт 25 сортов, 322 куста, учебные заказы, поступления, материалы и план. Цены, распределение кустов, места, заказы и условия скидок требуют сверки перед использованием в хозяйстве.

В отдельном терминале запустите витрину.

```bash
cd frontend
npm ci
npm run dev -- --host 127.0.0.1 --port 5179 --strictPort
```

Откройте [каталог](http://127.0.0.1:5179/catalog) или [форму входа](http://127.0.0.1:5179/login). Проверка готовности сервера доступна по адресу http://127.0.0.1:5179/api/ready.

## Docker Compose

Для нового проекта подготовьте .env по образцу .env.example. Задайте уникальный POSTGRES_PASSWORD, допустимый в адресе подключения. Для локального HTTP укажите COOKIE_SECURE=false и ALLOWED_ORIGINS=http://127.0.0.1:8080. При HTTPS используйте защищённые cookie и точный адрес сайта. Не включайте секреты и частные изображения в репозиторий.

```bash
docker compose up --build -d
docker compose exec api uv run --frozen python -m backend.app.cli create-seller --phone +79990000001
```

Замените номер на номер владельца. Пароль вводится скрыто. В составе проекта запускаются db, migrate, api и web. После создания таблиц migrate завершается. Nginx по умолчанию слушает адрес http://127.0.0.1:8080. В контейнерах справочники изначально пустые. Для резервного копирования базы и фотографий предназначен scripts/backup.sh.

## Вход покупателя

Покупатель регистрируется по имени, номеру телефона и паролю не короче восьми символов, затем входит тем же номером и паролем. Альтернативный способ — подтвердить собственный контакт через Telegram. Задайте TELEGRAM_BOT_USERNAME и TELEGRAM_BOT_TOKEN в окружении процесса API. При локальном запуске uvicorn переменные из файла можно передать параметром `--env-file .env`. Включайте TELEGRAM_POLLING=true только для отдельного тестового бота без другого получателя событий. Для webhook укажите TELEGRAM_WEBHOOK_SECRET и адрес /api/v1/telegram/webhook, отключите опрос. Активные ссылки входа действуют 10 минут в одном процессе API. После перезапуска запросите новую ссылку. TELEGRAM_NOTIFICATIONS=false отключает сообщения об изменении заказов.

## Проверки

Для pytest создайте отдельную пустую базу pionov_test и установите TEST_DATABASE_URL. Тесты очищают **только тестовые таблицы** перед каждым сценарием.

```bash
DATABASE_URL="$TEST_DATABASE_URL" uv run alembic -c backend/alembic.ini upgrade head
uv run python -m pytest backend/tests
uv run ruff check backend
uv run ruff format --check backend
npm --prefix frontend test
npm --prefix frontend run build
```

Для браузерных испытаний нужны запущенный Vite на 5179, API на 8000, учебная база с тем же DATABASE_URL, пароль DEMO_SELLER_PASSWORD и доступный из Node.js пакет playwright с Chromium. Прогоны создают записи в учебной базе. Уведомления при испытаниях отключите. Сначала соберите витрину, затем выполните команды из корня.

```bash
uv run python -m scripts.telegram_smoke
node scripts/browser.cjs shop
node scripts/browser.cjs owner
node scripts/browser.cjs daily
```

Первый сценарий открывает собранную форму входа и передаёт тестовые события обработчику Telegram через отдельный локальный процесс. Ответы сети Telegram заменены тестовым транспортом. Сеанс хранится в .runtime/kiosk/testbuyer.json. В режиме разработки параметр ?mockup=1 в адресе панели меняет представление таблиц на шаблон. Вернуться к данным можно через ?mockup=0. В производственной сборке режим отсутствует.
