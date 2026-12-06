"""Freeze human-readable report parameters alongside the calculation."""

from datetime import date

from sqlalchemy.orm import Session

from backend.app.models import Customer, Plot, Variety

from .analytics_report import VIEWS
from .exports import report_value
from .plan_actual_report import METRICS


def _date(value) -> str:
    if isinstance(value, str):
        value = date.fromisoformat(value)
    return value.strftime("%d.%m.%Y")


def document_context(db: Session, filters: dict, report: dict) -> dict:
    parameters: list[dict[str, str]] = []

    def add(label: str, value) -> None:
        if value is not None and value != "":
            parameters.append({"label": label, "value": str(value)})

    def reference(key, model, label, name):
        identifier = filters.get(key)
        if identifier is not None:
            row = db.get(model, identifier)
            add(label, name(row) if row is not None else "Не найден")

    if filters["type"] == "PLAN_ACTUAL":
        add("Сезон", filters.get("year"))
        add("Версия плана", filters["version"])
        add("На дату", _date(filters["as_of"]))
        add("Показатель", METRICS[filters["metric"]][0])
        if filters.get("season_start") and filters.get("season_end"):
            period = (
                f"{_date(filters['season_start'])} – {_date(filters['season_end'])}"
            )
        else:
            period = f"{filters['year']} год"
    elif filters["mode"] == "SEASON_COMPARISON":
        comparison = filters["comparison"]
        period = "Сезоны " + ", ".join(map(str, comparison["years"]))
        add(
            "Сопоставление",
            "По календарной дате"
            if comparison["alignment"] == "CALENDAR"
            else "По дню сезона",
        )
        add("Показатель", METRICS[comparison["metric"]][0])
    else:
        period = f"{_date(filters['start'])} – {_date(filters['end'])}"
        heading = VIEWS[filters["view"]][0]
        if filters["view"] == "PAYMENTS" or filters["basis"] == "paid":
            heading = "Фактические платежи"
        add("Вид отчёта", heading)
        if filters["view"] not in {"MATERIALS", "HARVEST", "PREORDERS_RECOMMENDATIONS"}:
            add(
                "Основание даты",
                {
                    "completed": "Выполненные продажи",
                    "created": "Оформленные заказы",
                    "paid": "Фактические платежи",
                }["paid" if filters["view"] == "PAYMENTS" else filters["basis"]],
            )
            add("Группировка", report_value("group_by", filters["group_by"]))
            if filters["mode"] == "CUMULATIVE":
                add("Динамика", "Нарастающим итогом")
    reference("variety_id", Variety, "Сорт", lambda row: row.name_ru or row.name)
    reference("customer_id", Customer, "Покупатель", lambda row: row.name)
    reference("plot_id", Plot, "Участок", lambda row: row.code)
    for key, label in (
        ("kind", "Тип продажи"),
        ("channel", "Канал"),
        ("status", "Статус заказа"),
    ):
        if key in filters:
            add(label, report_value(key, filters[key]))
    if filters.get("measures"):
        add("Показатели", ", ".join(metric["label"] for metric in report["metrics"]))
    return {"period_label": period, "document_parameters": parameters}
