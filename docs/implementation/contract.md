# Контракт реализации и общения агентов v1

Норматив: docs/TZ_Dom_pionov_v2.md. При конфликте ТЗ v2 выше AGENTS и старого прототипа, включая резерв сразу при создании и статусы в UPPERCASE. Реального HTML v4 в репозитории нет. Фактические данные не фабрикуются.

## Границы и коммуникация
- backend: backend/**, src/**, pyproject.toml, uv.lock, .env.example, alembic; владеет схемой БД и API. frontend: frontend/**, корневые package*.json, .hallmark/**. orchestrator: docs/**, deploy/**, scripts/**, compose*.yaml, README.md, CI. Не откатывать чужие изменения; работать в общем checkout. Коммиты/публикация не требуются.
- Перед кодом каждый исполнитель пишет docs/implementation/{backend,frontend}-tests.md: требование → сценарий → ожидаемый результат → уровень проверки; пишет и запускает тесты до реализации, сохраняет RED/GREEN доказательства в отчёте.
- Изменение API: сообщение orchestrator с методом/путём/старым и новым JSON/причиной; решение записывается здесь; затем уведомляется второй исполнитель. Нельзя молча менять имена полей или подменять сетевой сбой успехом.
- Отчёт docs/implementation/{backend,frontend}-report.md: реализовано, команды/результаты, RED/GREEN, ограничения и оставшиеся требования. Разделять тесты, реальный PostgreSQL, browser и внешние интеграции.
- После интеграции независимый code-reviewer read-only: ТЗ, безопасность, атомарность, отчётность, тесты. Замечания возвращаются владельцу файлов.

## Архитектура
Существующий uv проект сохраняется. Sync SQLAlchemy 2 + psycopg, FastAPI def endpoints, Pydantic2, PostgreSQL, Alembic; Vue3/TS/Vite/Pinia/Router + fetch, ECharts, lazy Three.js. Backend package backend/app; entry backend.app.main:app. API /api/v1. Vite proxy /api → localhost:8000. Compose: db, redis, migrate, api, worker, beat, web. POST /health отсутствует, GET /health для readiness.

## Общий wire format
IDs integer. Деньги и дробные количества — decimal strings, стебли int, даты YYYY-MM-DD; события ISO8601 UTC, UI Asia/Irkutsk. Коллекции — массив JSON. Ошибки {"detail":"русский текст"}; 401/403/404/409/422 имеют обычный смысл. Никаких фальшивых успешных ответов. Cookie auth, credentials include; CSRF cookie csrf_token + X-CSRF-Token для мутаций, кроме login/register (проверять Origin). Idempotency-Key обязателен при создании заказа и платежа, повтор ключа с другим payload → 409.

## Auth
POST /auth/register {phone,password,name} → user; POST /auth/login {phone,password} → user; GET /auth/me → user; POST /auth/logout; POST /auth/refresh. User {id,phone,name,role: BUYER|SELLER,phone_verified}. Непроверенный телефон не даёт чужую историю или скидку. Продавец через CLI. POST /auth/verification → одноразовый Telegram код; ручная проверка продавцом через POST /admin/users/{id}/verify-phone с обоснованием. Приватные запросы ограничены владельцем/ролью.

## Каталог и quote
GET /catalog/varieties → [{id,name,color,price,description,photo_url,active,available}]. GET /catalog/bouquets → [{id,name,description,photo_url,items,price}]. GET /catalog/materials → [{id,name,kind,color,unit,sale_price,available}]. Общий состав BouquetInput {kind:STEMS|READY|CUSTOM,source:CATALOG|QUIZ|CONSTRUCTOR|MANUAL,template_id?:int,flowers:[{variety_id,stage:BUD|OPEN,quantity}],packaging_id?:int,ribbon_id?:int}. CheckoutInput {items:BouquetInput[],fulfillment:PICKUP|TAXI,desired_date:date,recipient_name?:string,recipient_phone?:string,address?:string,comment?:string}. POST /orders/quote CheckoutInput → {flower_total,discount_percent,discount_amount,decoration_total,goods_total,taxi_total,total,prepayment_required,items}. Клиент не посылает авторитетную цену. Для продавца customer_id/channel могут задаваться дополнительно.

## Заказы
POST /orders CheckoutInput + Idempotency-Key → Order. GET /orders, GET /orders/{id}; POST /orders/{id}/cancel {reason}; POST /orders/{id}/repeat → новый CheckoutInput (не сохраняет заказ); GET /orders/{id}/photos, POST seller multipart, GET /media/{id} проверяет доступ.
Order {id,number,status,resource_status,channel,fulfillment,desired_date,created_at,completed_at,items,total,goods_total,flower_total,discount_amount,discount_percent,prepayment_required,paid_total,balance_due,history,customer_id}. Status NEW|AWAITING_PREPAYMENT|CONFIRMED|ASSEMBLING|READY|IN_DELIVERY|COMPLETED|CANCELLED. POST /admin/orders/{id}/status {status,reason?}; POST /admin/orders/{id}/payments {amount,method:CASH|TRANSFER,received_at?} + key; POST /admin/orders/{id}/refunds {amount,reason} + key. На READY фото обязательно. COMPLETED требует фактической полной оплаты. Отмена до сборки освобождает резервы, после не восстанавливает ресурсы автоматически.

## Продавец
GET /admin/dashboard → {revenue,active_orders,available_stems,low_materials,tasks}. GET/POST /admin/varieties; PATCH /admin/varieties/{id}. GET/POST /admin/plots, /admin/bushes, /admin/forecasts; GET/POST /admin/batches {variety_id,plot_id?,bush_id?,stage,quantity,cut_date}; POST /admin/batches/{id}/losses {quantity,reason}; GET /admin/inventory → batches with stock,reserved,available. GET/POST /admin/materials, POST /admin/materials/{id}/receipts {quantity,unit_cost}; GET /admin/customers; GET /admin/notifications, POST /admin/notifications/{id}/retry; GET/PATCH /admin/settings; GET /admin/recommendations. Управление нормами, шаблонами, сезоном — backend документирует уточнения до использования UI.

## Отчёты и дополнительные функции
Актуальные контракты справочников, планирования, архива продаж, каталога по стадиям, избранного, конструктора и версионированных снимков отчётов описаны в [контрактах редизайна](redesign-contracts.md).

GET /admin/reports?start=YYYY-MM-DD&end=YYYY-MM-DD&basis=completed|created|paid&view=sales|orders|payments&group_by=day|week|month (&variety_id,customer_id,kind,channel,status,plot_id) → {filters,summary:{revenue,stems,orders,average_order,plan,plan_actual,plan_percent,plan_deviation},series,customers,varieties,bouquets,materials,harvest,plan,payments,channels,preorders,unknown_dates}. GET /admin/reports/export?format=pdf|xlsx с теми же фильтрами, attachment. Пустая выборка действительно пустая, неизвестное null. POST /admin/imports/preview и /admin/imports/commit с rows и source, идемпотентный исторический импорт без расхода склада.
POST /recommendations {occasion,mood,color,size,budget,packaging_id?,desired_date} → {id,items,total,alternatives}. GET /favorites → variety ids, POST /favorites/{variety_id}, DELETE same. GET /reviews публичные approved; POST /orders/{id}/review {rating,text}; PATCH /admin/reviews/{id} {approved}.

## Критерии
K-01..26 из ТЗ; особый приоритет: K-02/03 конкурентный резерв, K-04/05 без двойного списания, K-06 предоплата, K-09 прогноз отдельно, K-13 телефон/скидки, K-14/15 отчёты, K-18 outbox при сбое Redis, K-19 чужой заказ/фото, K-21 fallback, K-26 импорт. Для невозможной без внешних данных проверки честно указать ограничение, не фабриковать прохождение.

## Уточнения интеграции (01.12)

- `POST /orders/quote` возвращает `quote_token`; внешний `POST /orders` и ручной заказ обязаны передавать его. Токен подписывает состав, заказчика и рассчитанные суммы. При изменении цены/правил сервер отвечает 409, клиент повторно показывает расчёт.
- `POST /admin/orders` принимает `customer_id`, `channel` и CheckoutInput. Для изменения существующего заказа quote дополнительно получает `edit_order_id`; `POST /admin/orders/{id}/composition` получает тот же состав и токен с Idempotency-Key. Номер сохраняется, старые позиции остаются неактивной историей. После начала сборки замена запрещена.
- `PATCH /admin/plots/{id}`, `/bushes/{id}`, `/forecasts/{id}`, `/materials/{id}` редактируют справочные поля; балансы не принимаются как произвольный payload. Для дефицита предусмотрено закрытие прогноза.
- `GET/POST /admin/bouquets`, `GET/POST /admin/material-norms`, `PATCH /admin/material-norms/{id}`, `GET/POST /admin/season-plans`, `GET/PUT /admin/loyalty-rules`, `GET /admin/reviews` и `PATCH /admin/reviews/{id}` обслуживают формы продавца; нормативные типы Pydantic опубликованы в OpenAPI.
- `POST /auth/recovery/request {phone}` отвечает нейтрально. Одноразовый токен отправляется только подтверждённому Telegram, в URL fragment `#token=...`; он не возвращается HTTP-запросившему и не попадает в URI журнала. `POST /auth/recovery/complete {token,password}` отзывает сессии и все ссылки восстановления.
- `GET /auth/notifications → {linked,enabled}`, `PATCH /auth/notifications {enabled}` требует CSRF и принадлежности аккаунту. Выключение относится к будущим операционным событиям; уже записанные outbox-события остаются в очереди. Рекламных рассылок нет.
- Каталог возвращает доступность по стадиям. Подбор передаёт фактические количества, стоимость с оформлением и `quantity_difference`, `price_difference`, `date_difference_days`.
- Отчёт дополнен `stem_series:[{date,variety_id,name,stems}]`, блоком `legacy`, средними/долями в тематических срезах. Фильтр типа включает известное оформление; фильтр сорта/участка атрибутирует цветочную часть. Для старого неизвестного оформления указывается неполнота; атрибуция возврата к неизвестной партии не фабрикуется.
- Все временные значения передаются ISO8601 с часовым смещением, PostgreSQL timestamptz хранит момент времени; отображение выполняется в Asia/Irkutsk.
