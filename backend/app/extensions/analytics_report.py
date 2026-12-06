"""Build the nine analytical views from recorded sales, orders and movements."""

from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import or_, select

from backend.app.models import (
    Customer,
    CutBatch,
    Movement,
    Order,
    Payment,
    Plot,
    Variety,
)

from .analytics_operations import preorder_recommendation_rows, sold_by_plot
from .exports import report_value
from .reports import average_order, build_report, utc_interval
from .season_facts import load_season_facts, local_day, season_ranges

VIEWS = {
    "SALES": ("Продажи", "series"),
    "VARIETIES": ("Сорта", "varieties"),
    "CUSTOMERS": ("Покупатели", "customers"),
    "BOUQUETS": ("Виды букетов", "bouquets"),
    "MATERIALS": ("Расходные материалы", "materials"),
    "HARVEST": ("Срезка и потери", "harvest"),
    "PAYMENTS": ("Платежи", "payments"),
    "CHANNELS": ("Каналы заказов", "channels"),
    "PREORDERS_RECOMMENDATIONS": ("Предзаказы и подбор букетов", "preorders"),
}
GROUP_FIELDS = {
    "VARIETIES": [
        ("name", "Сорт", None),
        ("stems", "Стебли", "шт."),
        ("orders", "Заказы", "шт."),
        ("revenue", "Выручка от цветов", "₽"),
    ],
    "CUSTOMERS": [
        ("name", "Покупатель", None),
        ("orders", "Покупки", "шт."),
        ("revenue", "Выручка", "₽"),
        ("average_order", "Средний чек", "₽"),
        ("discounts", "Скидки", "₽"),
    ],
    "BOUQUETS": [
        ("kind", "Вид продажи", None),
        ("items", "Позиций", "шт."),
        ("stems", "Стебли", "шт."),
        ("revenue", "Выручка", "₽"),
    ],
    "CHANNELS": [
        ("channel", "Канал", None),
        ("orders", "Заказы", "шт."),
        ("revenue", "Выручка", "₽"),
    ],
}
MATERIAL_FIELDS = [
    ("name", "Материал", None),
    ("unit", "Единица", None),
    ("opening", "Остаток на начало", None),
    ("received", "Поступило", None),
    ("consumed", "Израсходовано", None),
    ("adjustment", "Другие движения", None),
    ("closing", "Остаток на конец", None),
    ("reserved", "Текущий резерв", None),
    ("available", "Доступно сейчас", None),
    ("spent", "Учётная стоимость расхода", "₽"),
]
SALE_FILTERS = ("variety_id", "plot_id", "customer_id", "channel", "kind", "status")


def number(value):
    return str(value) if isinstance(value, Decimal) else value


def total(rows, key):
    return sum(
        (Decimal(str(row[key])) for row in rows if row.get(key) is not None), Decimal(0)
    )


def metric(key, label, value, unit="₽"):
    return {"key": key, "label": label, "value": number(value), "unit": unit}


def table(key, title, fields, rows, totals=None):
    columns = [{"key": k, "label": label, "unit": unit} for k, label, unit in fields]
    return {
        "key": key,
        "title": title,
        "columns": columns,
        "rows": rows,
        "totals": totals,
    }


def series(key, label, style, values):
    return {
        "key": key,
        "label": label,
        "style": style,
        "points": [{"x": x, "value": number(value)} for x, value in values],
    }


def chart(key, title, unit, *rows):
    return {"key": key, "title": title, "unit": unit, "series": list(rows)}


def bucket(day, group):
    if group == "week":
        return day - timedelta(days=day.weekday())
    if group == "month":
        return day.replace(day=1)
    return day


def _next(day, group):
    if group == "month":
        return day.replace(
            year=day.year + (day.month == 12), month=day.month % 12 + 1, day=1
        )
    return day + timedelta(days=7 if group == "week" else 1)


def _fill(rows, start, end, group, keys):
    if end < start:
        return []
    day = bucket(start, group)
    indexed = {r["date"]: r for r in rows}
    result = []
    while day <= end:
        label = day.isoformat()
        result.append(
            {"date": label, **{key: indexed.get(label, {}).get(key, 0) for key in keys}}
        )
        day = _next(day, group)
    return result


def _timeline(rows, *, key, label, mode, unit="₽"):
    running = Decimal(0)
    points = []
    is_cumulative = mode == "CUMULATIVE"
    for row in rows:
        amount = Decimal(str(row.get(key) or 0))
        running += amount
        if is_cumulative:
            row["cumulative"] = number(running)
        points.append((row["date"], running if is_cumulative else amount))
    return chart(
        "dynamics",
        (f"{label} нарастающим итогом" if is_cumulative else f"{label} по периодам"),
        unit,
        series(key, label, "line" if is_cumulative else "bar", points),
    )


def build_analytics(db, filters: dict, today):
    view = filters.get("view", "SALES")
    if view not in VIEWS:
        raise ValueError("Неизвестный вид отчёта")
    start, end = filters["start"], min(filters["end"], today)
    heading, key = VIEWS[view]
    group = filters.get("group_by", "day")
    mode = filters.get("mode", "PER_PERIOD")
    basis = filters.get("basis", "completed")
    parameters = {**filters, "end": end}

    if mode == "SEASON_COMPARISON":
        comparison = _comparison(db, filters, today)
        rows = _comparison_rows(comparison)
        return {
            "metrics": [],
            "charts": [comparison],
            "tables": [
                table(
                    "season_comparison",
                    "Сравнение с предыдущим выбранным сезоном",
                    [
                        ("year", "Сезон", None),
                        ("date", "До даты или дня сезона", None),
                        ("actual", "Накоплено", comparison["unit"]),
                        ("previous", "Сопоставимое значение", comparison["unit"]),
                        ("change", "Изменение", comparison["unit"]),
                        ("percent", "Изменение", "%"),
                    ],
                    rows,
                )
            ],
        }

    if view == "PAYMENTS" or (basis == "paid" and view == "SALES"):
        if any(
            filters.get(key) is not None for key in ("variety_id", "plot_id", "kind")
        ):
            raise ValueError(
                "Для платежей доступны фильтры по покупателю, каналу и статусу"
            )
        return _payments(db, parameters, group, mode)
    if view == "MATERIALS":
        rows = (
            _legacy_report(db, start, end, group, {}, "sales")["materials"]
            if start <= end
            else []
        )
        # Quantities can only be aggregated within one unit.
        units = defaultdict(list)
        for row in rows:
            units[row["unit"]].append(row)
        charts = (
            [
                chart(
                    "cost",
                    "Учётная стоимость расхода",
                    "₽",
                    series(
                        "spent",
                        "Стоимость",
                        "bar",
                        [(row["name"], row["spent"]) for row in rows],
                    ),
                )
            ]
            if rows
            else []
        )
        return {
            "metrics": [
                metric(
                    "material_cost", "Учётная стоимость расхода", total(rows, "spent")
                )
            ],
            "charts": charts,
            "tables": [
                table(
                    f"materials_{i}",
                    heading,
                    MATERIAL_FIELDS,
                    members,
                    {
                        "name": "Итого",
                        "unit": unit,
                        **{
                            k: number(total(members, k))
                            for k, _, _ in MATERIAL_FIELDS[2:]
                        },
                    },
                )
                for i, (unit, members) in enumerate(units.items())
            ]
            or [table(key, heading, MATERIAL_FIELDS, [])],
        }
    if view == "HARVEST":
        rows = _harvest(db, parameters) if start <= end else []
        fields = [
            ("variety", "Сорт", None),
            ("plot", "Участок", None),
            ("cut", "Срезано", "шт."),
            ("losses", "Потери", "шт."),
            ("sold", "Продано", "шт."),
        ]
        amounts = {k: total(rows, k) for k in ("cut", "losses", "sold")}
        return {
            "metrics": [
                metric(k, label, amounts[k], "шт.")
                for k, label in (
                    ("cut", "Срезано"),
                    ("losses", "Потери"),
                    ("sold", "Продано"),
                )
            ],
            "charts": [
                chart(
                    "harvest",
                    heading,
                    "шт.",
                    *[
                        series(
                            k,
                            label,
                            "bar",
                            [(f"{r['variety']} · {r['plot']}", r[k]) for r in rows],
                        )
                        for k, label in (
                            ("cut", "Срезано"),
                            ("losses", "Потери"),
                            ("sold", "Продано"),
                        )
                    ],
                )
            ]
            if rows
            else [],
            "tables": [
                table(key, heading, fields, rows, {"variety": "Итого", **amounts})
            ],
        }
    if view == "PREORDERS_RECOMMENDATIONS":
        return _operations(db, parameters)

    if basis == "created":
        return _created(db, parameters, group, mode)
    if basis != "completed":
        raise ValueError("Выберите основание даты, подходящее для отчёта")
    if view == "SALES":
        return _sales(db, parameters, group, mode)
    return _groups(db, parameters, group, mode)


def _legacy_report(db, start, end, group, filters, report_view):
    return build_report(
        db,
        start=start,
        end=end,
        basis="created" if report_view == "orders" else "completed",
        view=report_view,
        group_by=group,
        subtract_returns=report_view != "orders",
        **{k: filters.get(k) for k in SALE_FILTERS},
    )


def _facts(db, filters, *, archive=False):
    if filters["end"] < filters["start"] or filters.get("status") not in (
        None,
        "COMPLETED",
    ):
        return [], []
    params = {k: filters.get(k) for k in SALE_FILTERS if k != "status"}
    args = {
        "start": filters["start"],
        "end": filters["end"],
        "include_archive": archive,
        **params,
    }
    return (
        load_season_facts(db, metric="FLOWER_REVENUE", **args),
        load_season_facts(db, metric="SOLD_STEMS", **args),
    )


def _periods(money, stems, group):
    groups = defaultdict(
        lambda: {"revenue": Decimal(0), "stems": Decimal(0), "orders": set()}
    )
    for f in money:
        row = groups[bucket(f.date, group).isoformat()]
        row["revenue"] += f.value + f.decoration
        if f.order_id is not None and not f.is_return:
            row["orders"].add(f.order_id)
    for f in stems:
        groups[bucket(f.date, group).isoformat()]["stems"] += f.value
    return [
        {"date": day, **row, "orders": len(row["orders"])}
        for day, row in groups.items()
    ]


def _aggregate(money, stems, *, decorations=True):
    counts = {f.order_id for f in money if not f.is_return and f.order_id is not None}
    sale_amount = sum(
        (
            f.value + (f.decoration if decorations else 0)
            for f in money
            if f.order_id in counts
        ),
        Decimal(0),
    )
    return {
        "revenue": sum(
            (f.value + (f.decoration if decorations else 0) for f in money), Decimal(0)
        ),
        "orders": len(counts),
        "stems": sum((f.value for f in stems), Decimal(0)),
        "items": len(
            {f.item_id for f in money if not f.is_return and f.item_id is not None}
        ),
        "discounts": sum((f.discount for f in money), Decimal(0)),
        "average_order": average_order(sale_amount, len(counts)),
    }


def _sales(db, filters, group, mode):
    money, stems = _facts(db, filters)
    summary = _aggregate(money, stems)
    period = _fill(
        _periods(money, stems, group),
        filters["start"],
        filters["end"],
        group,
        ("revenue", "orders", "stems"),
    )
    money_chart = _timeline(period, key="revenue", label="Выручка", mode=mode)
    metrics = [
        metric("revenue", "Выручка от продаж", summary["revenue"]),
        metric(
            "flower_revenue",
            "Выручка от цветов",
            sum((f.value for f in money), Decimal(0)),
        ),
        metric(
            "decoration_revenue",
            "Выручка от оформления",
            None
            if filters.get("plot_id") or filters.get("variety_id")
            else sum((f.decoration for f in money), Decimal(0)),
        ),
        metric("stems", "Продано стеблей", summary["stems"], "шт."),
        metric("orders", "Выполнено заказов", summary["orders"], "шт."),
        metric("average_order", "Средний чек", summary["average_order"]),
        metric("discounts", "Скидки", summary["discounts"]),
    ]
    if filters["start"] <= filters["end"]:
        if not any(filters.get(k) for k in SALE_FILTERS):
            cost = _legacy_report(
                db, filters["start"], filters["end"], group, {}, "sales"
            )["materials"]
            metrics.append(
                metric(
                    "material_cost",
                    "Учётная стоимость расхода материалов",
                    total(cost, "spent"),
                )
            )
        if not any(
            filters.get(k) for k in ("customer_id", "channel", "kind", "status")
        ):
            harvest = _harvest(db, filters)
            metrics.append(
                metric("losses", "Потери цветов", total(harvest, "losses"), "шт.")
            )
    fields = [
        ("date", "Период", None),
        ("revenue", "Выручка", "₽"),
        ("orders", "Выполнено заказов", "шт."),
        ("stems", "Стебли", "шт."),
    ]
    if mode == "CUMULATIVE":
        fields.append(("cumulative", "Выручка нарастающим итогом", "₽"))
    tables = [
        table(
            "series",
            "Итоги по периодам",
            fields,
            period,
            {"date": "Итого", **summary, "cumulative": summary["revenue"]},
        )
    ]
    _add_archive(db, filters, tables, metrics)
    return {"metrics": metrics, "charts": [money_chart], "tables": tables}


def _add_archive(db, filters, tables, metrics):
    if any(
        filters.get(k) for k in ("plot_id", "customer_id", "channel", "kind", "status")
    ):
        return
    all_money, all_stems = _facts(db, filters, archive=True)
    by_variety = {}
    for fact in [*all_stems, *all_money]:
        if fact.order_id is None:
            by_variety.setdefault(
                (fact.variety_id, fact.variety_name),
                {"name": fact.variety_name, "stems": 0, "revenue": None},
            )
    if not by_variety:
        return
    for fact in all_stems:
        if fact.order_id is None:
            by_variety[fact.variety_id, fact.variety_name]["stems"] += fact.value
    for fact in all_money:
        if fact.order_id is None:
            row = by_variety[fact.variety_id, fact.variety_name]
            row["revenue"] = (row["revenue"] or Decimal(0)) + fact.value
    rows = list(by_variety.values())
    sums = {
        "name": "Итого",
        "stems": total(rows, "stems"),
        "revenue": total(rows, "revenue")
        if any(r["revenue"] is not None for r in rows)
        else None,
    }
    metrics.append(
        metric("archive_stems", "Продано стеблей по архиву", sums["stems"], "шт.")
    )
    tables.append(
        table(
            "archive",
            "Продажи по архиву",
            [
                ("name", "Сорт", None),
                ("stems", "Стебли с известной датой", "шт."),
                ("revenue", "Известная выручка от цветов", "₽"),
            ],
            rows,
            sums,
        )
    )


def _groups(db, filters, group, mode):
    view = filters["view"]
    title, key = VIEWS[view]
    money, stems = _facts(db, filters)
    fields = GROUP_FIELDS[view]
    group_value = {
        "VARIETIES": lambda f: (f.variety_id, f.variety_name),
        "CUSTOMERS": lambda f: f.customer_id,
        "BOUQUETS": lambda f: f.kind,
        "CHANNELS": lambda f: f.channel,
    }[view]
    by_group = defaultdict(lambda: ([], []))
    for i, events in enumerate((money, stems)):
        for f in events:
            if view == "VARIETIES" and f.variety_id is None and f.value == 0:
                continue
            by_group[group_value(f)][i].append(f)
    names = {}
    if view == "CUSTOMERS":
        names = dict(
            db.execute(
                select(Customer.id, Customer.name).where(
                    Customer.id.in_([v for v in by_group if v is not None])
                )
            ).all()
        )
    label_key = fields[0][0]
    rows = []
    for identity, (flows, quantities) in by_group.items():
        name = (
            identity[1]
            if view == "VARIETIES"
            else names.get(identity, "Без имени")
            if view == "CUSTOMERS"
            else report_value(label_key, identity) or "Не указан"
        )
        rows.append(
            {
                label_key: name,
                **_aggregate(flows, quantities, decorations=view != "VARIETIES"),
            }
        )
    rows.sort(key=lambda row: (-row["revenue"], row[label_key]))
    sums = _aggregate(money, stems, decorations=view != "VARIETIES")
    tables = [table(key, title, fields, rows, {label_key: "Итого", **sums})]
    bars = _bars(
        key,
        title,
        label_key,
        rows,
        "stems" if view in ("VARIETIES", "BOUQUETS") else "orders",
    )
    charts = [bars] if rows else []
    if view == "VARIETIES":
        if mode == "CUMULATIVE":
            period = _fill(
                _periods(money, stems, group),
                filters["start"],
                filters["end"],
                group,
                ("revenue",),
            )
            # Exclude unassigned decoration here as in the cultivar table.
            totals_by_day = defaultdict(Decimal)
            for fact in money:
                totals_by_day[bucket(fact.date, group).isoformat()] += fact.value
            for row in period:
                row["revenue"] = totals_by_day[row["date"]]
            charts.append(
                _timeline(period, key="revenue", label="Выручка от цветов", mode=mode)
            )
        metrics = [
            metric("revenue", "Выручка от цветов", sums["revenue"]),
            metric("stems", "Стебли", sums["stems"], "шт."),
        ]
        _add_archive(db, filters, tables, metrics)
    else:
        metrics = [
            metric("revenue", "Выручка", sums["revenue"]),
            metric("orders", "Выполнено заказов", sums["orders"], "шт."),
        ]
        if view == "CUSTOMERS":
            metrics.append(metric("discounts", "Скидки", sums["discounts"]))
        if view == "BOUQUETS":
            metrics.append(metric("items", "Продано позиций", sums["items"], "шт."))
    return {"metrics": metrics, "charts": charts, "tables": tables}


def _bars(key, title, label_key, rows, value_key):
    labels = {"stems": "Стебли", "orders": "Заказы", "revenue": "Выручка"}
    # Distinct buyers/cultivars may bear the same display name.
    seen = set()
    points = []
    for row in rows:
        label = row[label_key]
        x, i = label, 2
        while x in seen:
            x = f"{label} ({i})"
            i += 1
        seen.add(x)
        points.append((x, row.get(value_key, 0)))
    return chart(
        key,
        title,
        "₽" if value_key == "revenue" else "шт.",
        series(value_key, labels[value_key], "bar", points),
    )


def _created(db, filters, group, mode):
    view = filters["view"]
    title, key = VIEWS[view]
    empty = {"series": [], "summary": {}}
    raw = (
        _legacy_report(db, filters["start"], filters["end"], group, filters, "orders")
        if filters["start"] <= filters["end"]
        else empty
    )
    summary = raw["summary"]
    metrics = [
        metric("order_sum", "Сумма оформленных заказов", summary.get("order_sum") or 0),
        metric("orders", "Оформлено заказов", summary.get("orders") or 0, "шт."),
    ]
    if view == "SALES":
        rows = _fill(
            raw["series"],
            filters["start"],
            filters["end"],
            group,
            ("revenue", "orders", "stems"),
        )
        charts = [
            _timeline(rows, key="revenue", label="Сумма оформленных заказов", mode=mode)
        ]
        fields = [
            ("date", "Период", None),
            ("revenue", "Сумма заказов", "₽"),
            ("orders", "Оформлено заказов", "шт."),
            ("stems", "Стебли в заказах", "шт."),
        ]
        if mode == "CUMULATIVE":
            fields.append(("cumulative", "Сумма нарастающим итогом", "₽"))
        totals = {
            "date": "Итого",
            "revenue": summary.get("order_sum"),
            "stems": summary.get("stems"),
            "orders": summary.get("orders"),
            "cumulative": summary.get("order_sum"),
        }
    else:
        fields = [
            (
                k,
                "Сумма заказанных товаров"
                if k == "revenue"
                else "Оформлено заказов"
                if k == "orders"
                else label,
                unit,
            )
            for k, label, unit in GROUP_FIELDS[view]
            if k not in {"average_order", "discounts"}
        ]
        rows = raw.get(key, [])
        label = fields[0][0]
        rows = [{**row, label: report_value(label, row.get(label))} for row in rows]
        charts = (
            [
                _bars(
                    key,
                    title,
                    label,
                    rows,
                    "orders" if view in {"CHANNELS", "CUSTOMERS"} else "stems",
                )
            ]
            if rows
            else []
        )
        totals = {
            label: "Итого",
            "orders": summary.get("orders"),
            "stems": summary.get("stems"),
            "revenue": total(rows, "revenue"),
            "items": total(rows, "items"),
        }
    return {
        "metrics": metrics,
        "tables": [table(key, title, fields, rows, totals)],
        "charts": charts,
    }


def _payments(db, filters, group, mode):
    buckets = defaultdict(
        lambda: {"received": Decimal(0), "refunded": Decimal(0), "net": Decimal(0)}
    )
    if filters["start"] <= filters["end"]:
        lower, upper = utc_interval(filters["start"], filters["end"])
        stmt = (
            select(Payment)
            .join(Order, Order.id == Payment.order_id)
            .where(Payment.received_at >= lower, Payment.received_at < upper)
        )
        for key in ("channel", "status", "customer_id"):
            if filters.get(key) is not None:
                stmt = stmt.where(getattr(Order, key) == filters[key])
        for pay in db.scalars(stmt):
            row = buckets[bucket(local_day(pay.received_at), group).isoformat()]
            key = "received" if pay.kind == "PAYMENT" else "refunded"
            row[key] += pay.amount
            row["net"] = row["received"] - row["refunded"]
    rows = _fill(
        [{"date": day, **value} for day, value in buckets.items()],
        filters["start"],
        filters["end"],
        group,
        ("received", "refunded", "net"),
    )
    amounts = {k: total(rows, k) for k in ("received", "refunded", "net")}
    fields = [
        ("date", "Период", None),
        ("received", "Получено", "₽"),
        ("refunded", "Возвращено", "₽"),
        ("net", "Сальдо платежей", "₽"),
    ]
    if mode == "CUMULATIVE":
        fields.append(("cumulative", "Сальдо нарастающим итогом", "₽"))
    return {
        "metrics": [metric(k, label, amounts[k]) for k, label, _ in fields[1:4]],
        "charts": [_timeline(rows, key="net", label="Сальдо платежей", mode=mode)],
        "tables": [
            table(
                "payments",
                "Фактические платежи",
                fields,
                rows,
                {"date": "Итого", **amounts, "cumulative": amounts["net"]},
            )
        ],
    }


def _operations(db, filters):
    rows = (
        preorder_recommendation_rows(db, filters)
        if filters["start"] <= filters["end"]
        else []
    )
    known_status = {"NEW": "Новый", "READY": "Готов", "IN_DELIVERY": "В доставке"}
    order_ids = {row["order_id"] for row in rows if row["type"] == "Предзаказ"}
    selections = [row for row in rows if row["type"] == "Подбор"]
    for row in rows:
        row["status"] = known_status.get(
            row["status"], report_value("status", row["status"])
        )
        row["stage"] = {"BUD": "Бутон", "OPEN": "Раскрытый"}.get(row["stage"])
    ordered = sum(1 for row in selections if row["order_id"] is not None)
    figures = [
        ("preorders", "Предзаказы", len(order_ids)),
        ("selections", "Подборы", len(selections)),
        ("converted", "Оформлено после подбора", ordered),
    ]
    return {
        "metrics": [metric(k, label, value, "шт.") for k, label, value in figures],
        "charts": [
            chart(
                "activity",
                "Предзаказы и подбор",
                "шт.",
                series(
                    "counts",
                    "Количество",
                    "bar",
                    [(name, value) for _, name, value in figures],
                ),
            )
        ],
        "tables": [
            table(
                "operations",
                "Предзаказы и результаты подбора",
                [
                    ("type", "Тип", None),
                    ("created_date", "Дата", None),
                    ("order_id", "Заказ", None),
                    ("status", "Статус", None),
                    ("desired_date", "Дата получения", None),
                    ("variety", "Сорт", None),
                    ("stage", "Стадия", None),
                    ("quantity", "Стебли из прогноза", "шт."),
                    ("suggestions", "Предложено вариантов", "шт."),
                ],
                rows,
            )
        ],
    }


def _comparison(db, filters, today):
    selected = filters.get("comparison") or {}
    years = sorted(set(selected.get("years") or []))
    alignment = selected.get("alignment", "SEASON_DAY")
    metric_key = selected.get("metric", "FLOWER_REVENUE")
    if len(years) < 2:
        raise ValueError("Выберите не менее двух сезонов")
    ranges = season_ranges(db, years)
    if set(years) != ranges.keys():
        raise ValueError("Для выбранных сезонов нужны даты начала и окончания")
    rows = []
    for year in years:
        start, end = ranges[year]
        cutoff = min(end, today)
        facts = load_season_facts(
            db,
            start=start,
            end=cutoff,
            metric=metric_key,
            variety_id=filters.get("variety_id"),
            plot_id=filters.get("plot_id"),
        )
        by_date = defaultdict(Decimal)
        for fact in facts:
            by_date[fact.date] += fact.value
        accumulated, values, day = Decimal(0), [], start
        while day <= cutoff:
            accumulated += by_date[day]
            x = (
                (day - start).days + 1
                if alignment == "SEASON_DAY"
                else day.strftime("%m-%d")
            )
            values.append((x, accumulated))
            day += timedelta(days=1)
        rows.append(series(str(year), str(year), "line", values))
    return chart(
        "season_comparison",
        "Накопленная выручка от цветов"
        if metric_key == "FLOWER_REVENUE"
        else "Накопленные продажи стеблей",
        "₽" if metric_key == "FLOWER_REVENUE" else "шт.",
        *rows,
    )


def _comparison_rows(chart_data):
    result = []
    previous_points = {}
    for entry in chart_data["series"]:
        points = entry["points"]
        if not points:
            continue
        overlap = [point for point in points if point["x"] in previous_points]
        boundary = overlap[-1] if overlap else points[-1]
        value = Decimal(str(boundary["value"]))
        previous = previous_points.get(boundary["x"])
        result.append(
            {
                "year": entry["label"],
                "date": boundary["x"],
                "actual": value,
                "previous": previous,
                "change": value - previous if previous is not None else None,
                "percent": ((value - previous) * 100 / previous).quantize(
                    Decimal(".01")
                )
                if previous
                else None,
            }
        )
        previous_points = {point["x"]: Decimal(str(point["value"])) for point in points}
    return result


def _harvest(db, filters):
    start, end = filters["start"], filters["end"]
    lower, upper = utc_interval(start, end)
    query = (
        select(
            Variety.id,
            Variety.name_ru,
            Variety.name,
            Plot.id,
            Plot.code,
            Movement.kind,
            Movement.quantity,
        )
        .join(CutBatch, CutBatch.variety_id == Variety.id)
        .join(Movement, Movement.batch_id == CutBatch.id)
        .outerjoin(Plot, Plot.id == CutBatch.plot_id)
        .where(
            or_(
                (Movement.kind == "HARVEST") & CutBatch.cut_date.between(start, end),
                (Movement.kind == "LOSS")
                & (Movement.created_at >= lower)
                & (Movement.created_at < upper),
            )
        )
    )
    if filters.get("variety_id"):
        query = query.where(Variety.id == filters["variety_id"])
    if filters.get("plot_id"):
        query = query.where(Plot.id == filters["plot_id"])
    grouped = {}
    for vid, name_ru, name, pid, plot, kind, quantity in db.execute(query):
        row = grouped.setdefault(
            (vid, pid),
            {
                "variety": name_ru or name,
                "plot": plot or "Участок не указан",
                "cut": Decimal(0),
                "losses": Decimal(0),
                "sold": Decimal(0),
            },
        )
        row["cut" if kind == "HARVEST" else "losses"] += (
            quantity if kind == "HARVEST" else -quantity
        )
    sold = sold_by_plot(db, filters)
    names = {
        v.id: v.name_ru or v.name
        for v in db.scalars(
            select(Variety).where(Variety.id.in_({r["variety_id"] for r in sold}))
        )
    }
    plots = dict(
        db.execute(
            select(Plot.id, Plot.code).where(
                Plot.id.in_({r["plot_id"] for r in sold if r["plot_id"] is not None})
            )
        ).all()
    )
    for item in sold:
        vid, pid = item["variety_id"], item["plot_id"]
        row = grouped.setdefault(
            (vid, pid),
            {
                "variety": names[vid],
                "plot": plots.get(pid, "Участок не указан"),
                "cut": Decimal(0),
                "losses": Decimal(0),
                "sold": Decimal(0),
            },
        )
        row["sold"] += Decimal(item["sold"])
    return [
        {k: number(v) for k, v in row.items()}
        for row in sorted(grouped.values(), key=lambda r: (r["variety"], r["plot"]))
    ]
