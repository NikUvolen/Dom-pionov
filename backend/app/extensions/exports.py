"""Exports use the same already-aggregated payload as the JSON report."""

import os
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

LABELS = {
    "start": "Начало периода",
    "end": "Конец периода",
    "basis": "Основание даты",
    "view": "Раздел",
    "group_by": "Группировка",
    "revenue": "Выручка, руб.",
    "orders": "Заказы",
    "stems": "Стебли, шт.",
    "average_order": "Средний чек, руб.",
    "name": "Название",
    "variety_id": "Сорт",
    "channel": "Канал",
    "kind": "Вид",
    "date": "Дата",
    "unit": "Единица",
    "stock": "Остаток",
    "received": "Получено, руб.",
    "refunded": "Возвращено, руб.",
}

LABELS.update(
    {
        "order_sum": "Сумма заказов, руб.",
        "favorite_variety": "Любимый сорт",
        "average_bouquet": "Средняя стоимость букета, руб.",
        "share_percent": "Доля цветочной выручки, %",
        "custom_orders": "Заказы с индивидуальным букетом",
        "unknown_decoration_items": "Позиции без известной цены оформления",
        "plan": "План сезона, руб.",
        "plan_actual": "Факт сезона, руб.",
        "plan_percent": "Выполнение плана, %",
        "plan_deviation": "Отклонение, руб.",
        "customer_id": "Покупатель",
        "items": "Букеты, шт.",
        "opening": "Остаток на начало",
        "consumed": "Расход, в единицах материала",
        "adjustment": "Корректировки",
        "closing": "Остаток на конец",
        "unit_cost": "Учётная цена за единицу, руб.",
        "spent": "Расход материалов, руб.",
        "batch_id": "Партия",
        "plot_id": "Участок",
        "cut_date": "Дата срезки",
        "reserved": "Резерв",
        "year": "Год",
        "bush_count": "Кусты, шт.",
        "per_bush": "План на куст, руб.",
        "total": "Итого, руб.",
        "start_date": "Начало периода",
        "end_date": "Конец периода",
        "quantity": "Количество",
        "id": "Номер",
        "status": "Состояние",
        "dated_stems": "Стебли с известной датой, шт.",
        "known_amount": "Известная сумма, руб.",
        "unknown_amount_records": "Записи без суммы",
        "unknown_date_records": "Записи без даты",
        "note": "Примечание",
    }
)


def heading(key: str, section: str = "") -> str:
    if key == "received" and section in {"materials", "Расходники"}:
        return "Приход, в единицах материала"
    return LABELS.get(key, key)


SECTIONS = {
    "legacy": "Исторические продажи",
    "customers": "Покупатели",
    "varieties": "Сорта",
    "bouquets": "Букеты",
    "materials": "Расходники",
    "harvest": "Срезка и потери",
    "plan": "План-факт",
    "payments": "Платежи",
    "channels": "Каналы",
    "preorders": "Предзаказы",
    "series": "Динамика",
    "stem_series": "Динамика стеблей",
}


def report_value(key: str, value):
    labels = {
        "basis": {
            "completed": "Выполнение",
            "created": "Оформление",
            "paid": "Полный расчёт",
        },
        "view": {"sales": "Продажи", "orders": "Заказы", "payments": "Платежи"},
        "group_by": {"day": "День", "week": "Неделя", "month": "Месяц"},
        "channel": {
            "WEB": "Сайт",
            "TELEGRAM": "Telegram",
            "PHONE": "Телефон",
            "IN_PERSON": "Лично",
        },
        "kind": {"STEMS": "Поштучно", "CUSTOM": "Индивидуальный", "READY": "Готовый"},
        "status": {
            "NEW": "Новый",
            "COMPLETED": "Выполнен",
            "CANCELLED": "Отменён",
            "CONFIRMED": "Подтверждён",
            "ASSEMBLING": "Сборка",
            "READY": "Готов",
            "IN_DELIVERY": "Доставляется",
            "AWAITING_PREPAYMENT": "Ожидает предоплаты",
        },
    }
    return labels.get(key, {}).get(str(value), value)


def _cell(value):
    if isinstance(value, (dict, list)):
        return str(value)
    if isinstance(value, str):
        try:
            if len(value) == 10 and value[4] == "-" and value[7] == "-":
                return date.fromisoformat(value)
        except ValueError:
            pass
        try:
            if value and all(c in "-.0123456789" for c in value):
                return float(Decimal(value))
        except InvalidOperation:
            pass
        # Excel formulas in user supplied text must never execute.
        return "'" + value if value.startswith(("=", "+", "-", "@")) else value
    return value


def export_xlsx(payload: dict) -> bytes:
    book = Workbook()
    sheet = book.active
    sheet.title = "Обзор"
    sheet.append(["Фильтр", "Значение"])
    for key, value in payload.get("filters", {}).items():
        sheet.append([LABELS.get(key, key), _cell(report_value(key, value))])
    for key, value in payload.get("summary", {}).items():
        sheet.append([LABELS.get(key, key), _cell(report_value(key, value))])
    sheet.freeze_panes = "A2"
    for key, title in SECTIONS.items():
        rows = payload.get(key, [])
        if isinstance(rows, dict):
            rows = [rows]
        if not isinstance(rows, list):
            continue
        section = book.create_sheet(title)
        section.freeze_panes = "A2"
        keys = list(
            dict.fromkeys(k for row in rows if isinstance(row, dict) for k in row)
        )
        if keys:
            section.append([heading(column, key) for column in keys])
            for row in rows:
                if isinstance(row, dict):
                    section.append([_cell(report_value(k, row.get(k))) for k in keys])
            section.auto_filter.ref = (
                f"A1:{get_column_letter(len(keys))}{section.max_row}"
            )
    out = BytesIO()
    book.save(out)
    return out.getvalue()


def _font():
    paths = [
        os.getenv("REPORT_FONT_PATH", ""),
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    ]
    for path in paths:
        if path and Path(path).is_file():
            pdfmetrics.registerFont(TTFont("ReportCyrillic", path))
            return "ReportCyrillic"
    raise RuntimeError("Не найден шрифт кириллицы; задайте REPORT_FONT_PATH")


def chart_points(points: list[dict]) -> list[dict]:
    """Compact long periods without silently dropping dates or monetary sums."""
    ordered = sorted(points, key=lambda point: str(point.get("date", "")))
    step = max(1, (len(ordered) + 11) // 12)
    result = []
    for offset in range(0, len(ordered), step):
        group = ordered[offset : offset + step]
        first, last = str(group[0].get("date", "")), str(group[-1].get("date", ""))
        result.append(
            {
                "date": first if first == last else f"{first} — {last}",
                "revenue": str(
                    sum(
                        (Decimal(str(point.get("revenue", 0))) for point in group),
                        Decimal(0),
                    )
                ),
            }
        )
    return result


def export_pdf(payload: dict) -> bytes:
    out = BytesIO()
    font = _font()
    style = ParagraphStyle("report", fontName=font, fontSize=8, leading=11)
    section_style = ParagraphStyle(
        "section", parent=style, keepWithNext=True, spaceBefore=8
    )
    story = [
        Paragraph(
            "Дом пионов — отчёт",
            ParagraphStyle("title", parent=style, fontSize=16, leading=20),
        ),
        Spacer(1, 12),
    ]
    story.append(
        Paragraph(
            "Сформирован: " + datetime.now(UTC).strftime("%d.%m.%Y %H:%M UTC"), style
        )
    )
    points = chart_points(payload.get("series", []))
    if points:
        drawing = Drawing(500, 160)
        chart = VerticalBarChart()
        chart.x, chart.y, chart.width, chart.height = 45, 30, 430, 110
        chart.data = [[float(p.get("revenue", 0)) for p in points]]
        chart.categoryAxis.categoryNames = [str(p.get("date", "")) for p in points]
        chart.bars[0].fillColor = colors.HexColor("#9a556b")
        chart.categoryAxis.labels.fontName = font
        chart.categoryAxis.labels.fontSize = 6
        chart.valueAxis.labels.fontName = font
        chart.valueAxis.labels.fontSize = 7
        drawing.add(chart)
        story.extend([Paragraph("Динамика суммы, руб.", style), drawing])
    for section, rows in [
        ("Фильтры", payload.get("filters", {})),
        ("Показатели", payload.get("summary", {})),
        *((title, payload.get(key, [])) for key, title in SECTIONS.items()),
    ]:
        if isinstance(rows, dict):
            rows = [rows]
        if not rows or not isinstance(rows, list):
            continue
        keys = list(
            dict.fromkeys(k for row in rows if isinstance(row, dict) for k in row)
        )
        if not keys:
            continue
        story.append(Paragraph(escape(section), section_style))
        if len(keys) > 6:
            data = [[Paragraph("Показатель", style), Paragraph("Значение", style)]] + [
                [
                    Paragraph(escape(heading(str(k), section)), style),
                    Paragraph(
                        escape(str(report_value(str(k), v) if v is not None else "—")),
                        style,
                    ),
                ]
                for row in rows
                if isinstance(row, dict)
                for k, v in row.items()
            ]
            widths = [170.0, 340.0]
        else:
            data = [
                [Paragraph(escape(heading(str(k), section)), style) for k in keys]
            ] + [
                [
                    Paragraph(
                        escape(
                            str(
                                report_value(str(k), row.get(k))
                                if row.get(k) is not None
                                else "—"
                            )
                        ),
                        style,
                    )
                    for k in keys
                ]
                for row in rows
                if isinstance(row, dict)
            ]
            widths = [510 / len(keys)] * len(keys)
        table = Table(data, colWidths=widths, repeatRows=1)
        table.setStyle(
            TableStyle(
                [
                    ("FONTNAME", (0, 0), (-1, -1), font),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LINEBELOW", (0, 0), (-1, -1), 0.2, colors.grey),
                ]
            )
        )
        story.extend([table, Spacer(1, 10)])

    def footer(canvas, doc):
        canvas.setFont(font, 8)
        canvas.drawRightString(A4[0] - 36, 20, str(doc.page))

    SimpleDocTemplate(
        out, pagesize=A4, leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36
    ).build(story, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()
