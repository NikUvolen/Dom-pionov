# Контракты backend и frontend для редизайна

Целевой обмен для этапов 3–8 [ТЗ](redesign-spec.md). Текущий API описан в [базовом контракте](contract.md), визуальные профили — в [контракте каталога](peony-visual-contract.md). Этап 2 поставляет схему БД и сохраняет прежний обмен.

## Общие правила

Префикс маршрутов — `/api/v1`. Административные маршруты требуют продавца, мутации используют действующий CSRF. Публичный каталог публикует только сведения для покупателя. В новых DTO деньги и дробные физические количества передаются десятичными строками, кусты и стебли — целыми числами, даты — `YYYY-MM-DD`, события — ISO 8601 с зоной. Границы интервалов включительны, операции группируются в `Asia/Irkutsk`. `null` означает неизвестное или неприменимое значение согласно полю DTO.

Пропущенные поля PATCH сохраняются, явный `null` очищает nullable-поле. Ответы чтения — `200`, создания — `201`. Ошибки сохраняют FastAPI `detail`, конфликт состояния — `409`, ошибка входа — `422`, недоступный ресурс — `404`. Frontend сохраняет незаписанный ввод при ошибке, backend публикует OpenAPI и проверяет DTO контрактными тестами.

## 3. Справочники и главная

| Маршрут относительно `/admin` | Обмен |
|---|---|
| `GET/POST /references/{resource}`, `PATCH /references/{resource}/{id}` | `resource` — `color-groups,colors,material-kinds,measurement-units`. GET принимает `q?,active?` и возвращает массив DTO по имени и ID. POST/PATCH возвращают сохранённый DTO. |
| `GET/POST /materials`, `PATCH /materials/{id}` | К прежнему SKU добавить `kind_id,unit_id,color_id,active`. В чтении добавить `kind_ref,unit_ref,color_ref,available` (`stock-reserved`). При записи через НСИ backend сохраняет согласованные старые поля `kind,unit,color`. |
| `POST /materials/{id}/receipts` | Сохраняет вход `{quantity,unit_cost}`, возвращает обновлённый материал. Сумма поступления равна количеству × учётная цена. |
| `GET /materials/{id}/movements?start&end&limit&offset` | `{items,total}` со временем, типом, количеством в единице SKU, автором и основанием движения. |
| `/material-norms` | Добавить `kind_id` и проверять соответствие единице нормы. Сохранять `min_stems,max_stems,quantity,increment_per_ten` и запрет пересечений. |
| `/varieties`, `/plots`, `/bushes`, `/customers`, `/bouquets` | Переиспользовать существующие маршруты и ID. Для длинных списков поддержать `q`, для кустов — совместные фильтры `plot_id?,variety_id?,active?`. Стадии, типы оплаты, получения и каналы — существующие enum API. |
| `GET /dashboard` | Сохранить `active_orders,available_stems,low_materials,tasks` и добавить `season:{year,revenue,plan_percent}|null`, `awaiting_prepayment`, `revenue_series:[{date,cumulative}]`, `upcoming_orders:[{id,desired_date,status}]`. Процент поступает из актуальной утверждённой версии после этапа 4. |

DTO группы — `{id,name,active}`. Цвет добавляет `group_id:int|null,hex_code:string`, вид добавляет стабильный `code`, единица — `code,symbol`. Пример POST цвета — `{"name":"Лавандовый","hex_code":"#AB93CD","group_id":null}`. Сервер нормализует HEX к верхнему регистру и возвращает ID. Имя уникально без учёта регистра и пробелов. Деактивация выполняется через PATCH `{"active":false}`; исторические ссылки сохраняются.

В добровольном отсутствии цвета, например у бесцветной плёнки, `color_id=null`. У legacy SKU `kind_id` и `unit_id` тоже могут быть неизвестны. Текущий API читает исходные строки. Его старые записи не присваивают ссылки по догадке, а редактирование строки сбрасывает изменившуюся связь. Перед переводом клиента на НСИ сверить записи с пустыми ссылками. Новая запись требует вид, единицу и применимые правила расчёта расхода, резерва и стоимости. Лента и плёнка требуют метры, бумага — метры либо штуки согласно правилам нормы; для прочих допустимы метры, штуки и граммы при применимой норме. Для SKU с движениями смена единицы требует отдельной процедуры преобразования. Разные физические единицы не суммируются.

## 4. Планирование

Целевой ресурс `/admin/planning/seasons` расширяет существующий процесс. Один `season_plans.id` на год. Рабочие строки хранятся в `season_plan_varieties`, снимки в `season_plan_versions` по ключу `(plan_id,version)`.

- `GET /admin/planning/seasons` возвращает `[{id,year,start_date,end_date,status,latest_version}]`. `GET /admin/planning/seasons/{id}` добавляет `bush_count,per_bush,planned_revenue,rows,draft_token`. `draft_token` — непрозрачный хеш актуального черновика, вычисляемый под блокировкой плана, `null` для утверждённого плана.
- `POST /admin/planning/seasons` принимает `{year,start_date,end_date,per_bush}`. PATCH принимает `{draft_token,start_date?,end_date?,per_bush?,rows?}`. Вход строки — `{variety_id,opening_stems,planned_cut_stems,planned_sold_stems,revenue_override}`, переданный список заменяет строки целиком. Сервер определяет число кустов по активным посадкам, проверяет начальные остатки и предел `planned_sold_stems <= planned_cut_stems + opening_stems`. Дубликат сорта отклоняется.
- `POST /admin/planning/seasons/{id}/approve` принимает `{draft_token}`. Требует известные даты и валидные строки. Под блокировкой плана проверяет токен, фиксирует параметры, название каждого сорта, число кустов и все показатели, прибавляет 1 к последней версии. Запись версии, изменение статуса и фиксация автора происходят в одной транзакции. При устаревшем токене — `409`. Ответ — утверждённая версия.
- `POST /admin/planning/seasons/{id}/revisions` принимает `{base_version}` и открывает явный черновик корректировки по актуальной версии. Если уже есть черновик или версия устарела, возвращает `409`. Редактор читает рабочие строки, отчёт — сохранённый снимок.
- `GET /admin/planning/seasons/{id}/versions` возвращает метаданные публикаций. `GET /admin/planning/seasons/{id}/versions/{version}` возвращает `{plan_id,version,year,start_date,end_date,bush_count,per_bush,planned_revenue,approved_at,approved_by,rows}`. Снимок строки включает `variety_id,variety_name,bush_count,opening_stems,planned_cut_stems,planned_sold_stems,revenue_override,planned_revenue`. `rows=null` у старых утверждений без сортовых данных.

Выручка строки = `revenue_override` либо `bush_count × per_bush`. При сортовой детализации итог равен сумме строк. Прежний общий план равен `bush_count × per_bush`, его даты могут быть неизвестны. Прежний POST уже фиксирует ID, названия и число активных кустов каждого сорта. В таком снимке начальные остатки и планы срезки и продаж равны `null`, поскольку прежняя форма их не собирает. До включения черновиков перевести прежний GET и существующий отчёт на чтение утверждённых снимков. Прежний POST адаптировать или отключить после переключения всех клиентов.

## 5–6. Конструктор, каталог, избранное

- `GET /catalog/materials` сохраняет `id,name,kind,color,unit,sale_price,available` и добавляет `color_ref:{id,name,hex_code}|null` и `kind_code` (код вида из справочника или сохранённый код прежнего SKU). Для неизвестного цвета используется нейтральное оформление. Three.js меняет свойства существующих поверхностей в зависимости от вида материала и сохраняет положение камеры. Корзина и `/orders/quote` передают действующие `packaging_id?,ribbon_id?`. Наличие, нормы, скидку и цену проверяет сервер.
- `GET /catalog/varieties?q?&desired_date?` сохраняет визуальный профиль и `availability` по стадиям. Добавить `stage_availability:{BUD:StageAvailability,OPEN:StageAvailability}`, где `StageAvailability={stock:int,preorder:int,status:"IN_STOCK"|"PREORDER"|"UNAVAILABLE"}`. Физическое наличие учитывает резервы. `preorder` проверяется для указанной будущей даты с учётом прогноза и настроек, без даты равен нулю. Статус выбирается сначала по физическому наличию, затем по прогнозу.
- Публичные и административные DTO сорта добавляют `shade,flower_form,fragrance_intensity,fragrance_description,bud_diameter_min_cm,bud_diameter_max_cm,bloom_diameter_min_cm,bloom_diameter_max_cm,stem_length_min_cm,stem_length_max_cm`. Поля допускают `null`; карточка отображает заполненные характеристики. Технические параметры визуального профиля сохраняют действующий контракт.
- Избранное использует `GET /favorites` и `POST/DELETE /favorites/{variety_id}` с текущей авторизацией. Один клиентский store обслуживает каталог, страницу избранного и фильтр конструктора. Приёмка включает изоляцию аккаунтов и повторную загрузку страницы.

## 7. Архив продаж и отчёты

Сохранить `POST /admin/imports/preview` и `POST /admin/imports/commit`. Поля строки остаются `source_id,variety,quantity,sold_on?,amount?`. Добавить nullable `variety_id,linked_order_id` и `revenue_basis:UNKNOWN|FLOWERS_ONLY|TOTAL`. Поля старых строк сохраняются, денежный состав по умолчанию `UNKNOWN`. Связь с заказом задаётся только при подтверждённом совпадении. Отчёт и прогноз учитывают одну продажу по одному источнику, системный завершённый заказ приоритетен при такой связи. Исторический импорт не создаёт заказ, оплату, скидку, движение или резерв.

- `GET /admin/archive-sales?start?&end?&variety_id?&limit&offset` возвращает `{items,total}`. Записи без даты доступны в архиве отдельно от выборки по периоду. `PATCH /admin/archive-sales/{id}` принимает `variety_id?,linked_order_id?,revenue_basis?`. Для ручной записи использовать действующий импорт одной строки со стабильным `source_id`.
- `GET/POST /admin/historical-seasons`, `PATCH /admin/historical-seasons/{year}` работают с `{year,start_date,end_date}`. `PUT /admin/historical-seasons/{year}/coverage/{metric}` принимает `{confirmed:boolean}`, возвращает `{season_year,metric,confirmed,confirmed_by,confirmed_at}`. Метрики — `SOLD_STEMS,FLOWER_REVENUE,CUT_STEMS`. Подтверждение относится к известному периоду и показателю. Изменение диапазона сбрасывает подтверждения сезона.

### Формирование отчёта

`POST /admin/report-runs` принимает один из двух DTO и строит набор данных с одной отметкой времени. Фильтры проходят серверную валидацию и сохраняются в нормализованном виде. Существующий маршрут отчёта сохраняется до переключения клиента.

- Аналитика — `{type:"ANALYTICS",start,end,view,group_by,basis,mode,variety_id?,customer_id?,plot_id?,kind?,channel?,status?,measures?,comparison?}`. `view` — `SALES|VARIETIES|CUSTOMERS|BOUQUETS|MATERIALS|HARVEST|PAYMENTS|CHANNELS|PREORDERS_RECOMMENDATIONS`. `group_by` — `day|week|month`, `basis` — `completed|created|paid`, `mode` — `PER_PERIOD|CUMULATIVE|SEASON_COMPARISON`. `comparison={years:int[],alignment:"CALENDAR"|"SEASON_DAY",metric:"FLOWER_REVENUE"|"SOLD_STEMS"}`. Возвраты учитываются однократно согласно выбранной базе. Завершение требует оплаты и выдачи согласно существующей бизнес-логике.
- План-факт — `{type:"PLAN_ACTUAL",plan_id,version,as_of,metric,variety_id?}`. Версия утверждена. Факт по выручке от цветов исключает оформление. Показатели `plan,actual,deviation,execution_percent,forecast,forecast_deviation` возвращаются с единицей; неизвестный план или недостаточный прогноз — `null`. При нулевом плане процент — `null`. Сорт с фактом без плана входит в фактический итог, план по нему — `null`. Дата факта ограничена датой формирования и концом сезона.

Ответ — `{id,type,generated_at,expires_at,filters,metrics,charts,tables,forecast_details?}`. Элемент `metrics` содержит `key,label,value,unit`. График содержит `key,title,unit,series`, ряд — `key,label,style,points:[{x,value}]`. Таблица содержит `key,title,columns:[{key,label,unit}],rows,totals`. Строки и итоги используют ключи колонок. `GET /admin/report-runs/{id}/pdf` и `/xlsx` возвращают файлы из этого снимка данных с проверкой доступа владельца. PDF предпросмотра использует тот же ресурс. Применяется существующее ограничение параллельных выгрузок, просроченный снимок возвращает `404`. Для новой выборки клиент создаёт отчёт явным действием.

### Статистический прогноз

Backend выравнивает прошедшие сезоны по числу дней с начала сезона. Для каждого завершённого сопоставимого сезона с подтверждённой полнотой и положительным итогом берёт долю метрики к этому дню. Требуется минимум два сезона после фильтрации, средняя доля не ниже 10%. Этот стартовый порог ограничивает усиление ранних колебаний делением максимум на 0,1. Прогноз = текущий факт / средняя доля. Денежная архивная запись подходит только с известной датой, известной суммой и сопоставимым составом выручки; для прогноза срезки используются данные срезки. Линия продолжает текущий факт до конца сезона по усреднённому профилю.

`forecast_details={status,cohort_years,alignment,average_share}`, где `status:AVAILABLE|INSUFFICIENT_DATA|SEASON_ENDED`, `average_share` — десятичная строка либо `null`. Для недостаточных данных итог и прогнозная серия отсутствуют. Горизонтальная линия плана означает сезонную цель. Прогноз не записывает данные в утверждённые планы, остатки и операционный прогноз срезки.

## 8. Приёмка

Backend предоставляет OpenAPI и воспроизводимый сценарий. Frontend проверяет реальные запросы и ошибки на целевых ширинах. Проверку Telegram выполнять с отдельно разрешённой тестовой конфигурацией. Отчётные файлы проверять фактической выгрузкой и сравнением итогов со снимком.
