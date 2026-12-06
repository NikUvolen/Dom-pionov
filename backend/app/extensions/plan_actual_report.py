"""Approved plan versus season facts and a historical-share projection."""

from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from functools import partial

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models import SeasonPlanVersion

from .models import HistoricalSeason, HistoricalSeasonCoverage
from .season_facts import Fact, load_season_facts

MIN_SHARE = Decimal(".10")
METRICS = {
    "FLOWER_REVENUE": ("Выручка от цветов", "₽", "planned_revenue"),
    "SOLD_STEMS": ("Продано цветов", "шт.", "planned_sold_stems"),
    "CUT_STEMS": ("Срезано цветов", "шт.", "planned_cut_stems"),
}


def forecast_profile(current, history, season_days):
    """Align the past on season day and use its remaining shape for the forecast."""
    details = {
        "status": "INSUFFICIENT_DATA",
        "alignment": "SEASON_DAY",
        "cohort_years": [],
        "average_share": None,
    }
    if len(current) >= season_days:
        details["status"] = "SEASON_ENDED"
        return None, [], details
    if not current or current[-1] <= 0:
        return None, [], details
    position = len(current) - 1
    cohorts = {
        year: values
        for year, values in history.items()
        if len(values) > position and values[-1] > 0
    }
    details["cohort_years"] = sorted(cohorts)
    if len(cohorts) < 2:
        return None, [], details

    def mean_share_at(day):
        return sum(
            (v[min(day, len(v) - 1)] / v[-1] for v in cohorts.values()), Decimal(0)
        ) / len(cohorts)

    share = mean_share_at(position)
    details["average_share"] = str(share)
    if share < MIN_SHARE or share > 1:
        return None, [], details
    actual = current[-1]
    result = actual / share
    end_share = mean_share_at(season_days - 1)
    if share == 1:
        series = [actual] * (season_days - position)
    else:
        if end_share <= share:
            return None, [], details
        series = [
            actual
            + (result - actual) * (mean_share_at(day) - share) / (end_share - share)
            for day in range(position, season_days)
        ]
        series[-1] = result
    details["status"] = "AVAILABLE"
    return result, series, details


def cumulative(facts: list[Fact], start: date, end: date) -> list[Decimal]:
    by_day: dict[date, Decimal] = defaultdict(Decimal)
    for fact in facts:
        by_day[fact.date] += fact.value
    values = []
    total = Decimal(0)
    for step in range((end - start).days + 1):
        total += by_day[start + timedelta(days=step)]
        values.append(total)
    return values


def _number(value, unit):
    if value is None:
        return None
    if unit == "шт.":
        return int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return str(value.quantize(Decimal(".01"), rounding=ROUND_HALF_UP))


def _difference(plan, actual):
    return actual - plan if plan is not None and actual is not None else None


def _percent(plan, actual):
    return actual * 100 / plan if plan and actual is not None else None


def build_plan_actual(db: Session, filters: dict, today: date) -> dict:
    version = db.get(SeasonPlanVersion, (filters["plan_id"], filters["version"]))
    if version is None:
        raise ValueError("Утверждённая версия плана не найдена")
    metric = filters["metric"]
    variety = filters.get("variety_id")
    title, unit, field = METRICS[metric]
    number = partial(_number, unit=unit)
    # Older approvals may lack start/end dates. Their annual plan remains
    # readable, but does not define a season suitable for extrapolation.
    known_dates = bool(version.start_date and version.end_date)
    start = version.start_date or date(version.year, 1, 1)
    end = version.end_date or date(version.year, 12, 31)
    as_of = min(filters["as_of"], today, end)
    load = partial(load_season_facts, db, metric=metric, variety_id=variety)
    facts = load(start=start, end=as_of)
    actual_series = cumulative(facts, start, as_of)
    actual = actual_series[-1] if actual_series else Decimal(0)

    raw_rows = version.variety_snapshot
    reported = {}
    for row in raw_rows or []:
        vid = row["variety_id"]
        if variety is not None and vid != variety:
            continue
        planned = row.get(field)
        reported[(vid, "")] = [
            row["variety_name"],
            Decimal(str(planned)) if planned is not None else None,
            Decimal(0),
        ]
    for fact in facts:
        key = (
            fact.variety_id,
            "" if fact.variety_id is not None else fact.variety_name,
        )
        reported.setdefault(key, [fact.variety_name, None, Decimal(0)])[2] += fact.value
    if metric == "FLOWER_REVENUE" and variety is None:
        plan = version.planned_revenue
    elif variety is not None:
        plan = reported.get((variety, ""), [None, None])[1]
    elif raw_rows is not None and all(row.get(field) is not None for row in raw_rows):
        plan = sum(
            (row[1] for row in reported.values() if row[1] is not None), Decimal(0)
        )
    else:
        plan = None

    history = {}
    if known_dates and facts and as_of < end and as_of >= start:
        seasons = db.scalars(
            select(HistoricalSeason)
            .join(
                HistoricalSeasonCoverage,
                HistoricalSeasonCoverage.season_year == HistoricalSeason.year,
            )
            .where(
                HistoricalSeason.year < version.year,
                HistoricalSeason.end_date < min(today, start),
                HistoricalSeasonCoverage.metric == metric,
            )
            .order_by(HistoricalSeason.year)
            .limit(30)
        )
        for season in seasons:
            past_facts = load(start=season.start_date, end=season.end_date)
            values = cumulative(past_facts, season.start_date, season.end_date)
            if values:
                history[season.year] = values
    season_days = (end - start).days + 1
    forecast, projected, details = forecast_profile(actual_series, history, season_days)
    if forecast is not None and unit == "шт.":
        forecast = forecast.quantize(Decimal(1), rounding=ROUND_HALF_UP)

    metrics = [
        {"key": key, "label": label, "value": _number(value, suffix), "unit": suffix}
        for key, label, value, suffix in [
            ("plan", "План на сезон", plan, unit),
            ("actual", "Факт", actual, unit),
            ("deviation", "Отклонение от плана", _difference(plan, actual), unit),
            ("execution_percent", "Выполнение плана", _percent(plan, actual), "%"),
            ("forecast", "Прогноз на конец сезона", forecast, unit),
            (
                "forecast_deviation",
                "Прогнозное отклонение",
                _difference(plan, forecast),
                unit,
            ),
        ]
    ]

    def line(key, label, style, values, start_day):
        return {
            "key": key,
            "label": label,
            "style": style,
            "points": [
                {
                    "x": (start_day + timedelta(days=i)).isoformat(),
                    "value": number(value),
                }
                for i, value in enumerate(values)
            ],
        }

    trend = [line("actual", "Факт", "line", actual_series, start)]
    if plan is not None:
        trend.append(
            line("target", "Цель сезона", "target", [plan] * season_days, start)
        )
    if projected:
        trend.append(line("forecast", "Прогноз", "forecast", projected, as_of))

    def result_row(name, expected, observed):
        return {
            "name": name,
            "plan": number(expected),
            "actual": number(observed),
            "deviation": number(_difference(expected, observed)),
            "execution_percent": _number(_percent(expected, observed), "%"),
        }

    # Distinct cultivar IDs stay separate even if they happen to have identical names.
    rows = []
    grouped: dict[str, list[dict]] = {key: [] for key in ("plan", "actual")}
    used_labels: set[str] = set()
    for (vid, _), (name, expected, observed) in sorted(
        reported.items(), key=lambda e: (e[1][0], e[0][0] or 0)
    ):
        rows.append(result_row(name, expected, observed))
        caption = name
        index = 2
        while caption in used_labels:
            caption = f"{name} ({index})"
            index += 1
        used_labels.add(caption)
        grouped["plan"].append({"x": caption, "value": number(expected)})
        grouped["actual"].append({"x": caption, "value": number(observed)})
    return {
        "normalized_filters": {
            "as_of": as_of,
            "season_start": version.start_date,
            "season_end": version.end_date,
            "year": version.year,
        },
        "metrics": metrics,
        "forecast_details": details,
        "charts": [
            {
                "key": "season_trend",
                "title": f"План, факт и прогноз. {title}",
                "unit": unit,
                "series": trend,
            },
            {
                "key": "cultivars",
                "title": "План и факт по сортам",
                "unit": unit,
                "series": [
                    {"key": key, "label": label, "style": "bar", "points": grouped[key]}
                    for key, label in (("plan", "План"), ("actual", "Факт"))
                ],
            },
        ],
        "tables": [
            {
                "key": "deviations",
                "title": "Отклонения по сортам",
                "columns": [
                    {"key": "name", "label": "Сорт", "unit": None},
                    {"key": "plan", "label": "План", "unit": unit},
                    {"key": "actual", "label": "Факт", "unit": unit},
                    {"key": "deviation", "label": "Отклонение", "unit": unit},
                    {"key": "execution_percent", "label": "Выполнение", "unit": "%"},
                ],
                "rows": rows,
                "totals": result_row("Итого", plan, actual),
            }
        ],
    }
