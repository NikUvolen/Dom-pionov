"""Owner reports. Sales are dated by completion in the kiosk's local time."""

import io
import os
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Response
from openpyxl import Workbook
from openpyxl.chart import LineChart, Reference
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from pydantic import BaseModel, Field
from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.graphics.shapes import Line as ChartLine
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .auth import csrf, require_seller
from .daily import once
from .db import get_db
from .models import (
    CutBatch,
    FlowerVariety,
    FlowerWriteOff,
    Material,
    MaterialMovement,
    Order,
    OrderItem,
    OrderItemFlower,
    PlanLine,
    SeasonPlan,
)

router = APIRouter(prefix="/admin", dependencies=[Depends(require_seller)])
ZONE = ZoneInfo("Asia/Irkutsk")
DB = Depends(get_db)


def amount(value: Decimal) -> float:
    return float(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def sales(start: date, end: date):
    if start > end or end == date.max:
        raise HTTPException(422, "Проверьте границы периода")
    return (
        Order.status == "COMPLETED",
        Order.is_paid.is_(True),
        Order.completed_at >= datetime.combine(start, time.min, ZONE),
        Order.completed_at < datetime.combine(end + timedelta(days=1), time.min, ZONE),
    )


@router.get("/plan")
def plan(year: int, db: Session = DB):
    if not 1900 <= year <= 9998:
        raise HTTPException(422, "Укажите корректный год")
    saved = db.scalar(select(SeasonPlan).where(SeasonPlan.year == year))
    start, end, target = (
        (saved.start_date, saved.end_date, saved.planned_revenue)
        if saved
        else (date(year, 1, 1), date(year, 12, 31), Decimal(0))
    )
    daily: dict[date, Decimal] = defaultdict(Decimal)
    for stamp, value in db.execute(
        select(Order.completed_at, Order.total).where(*sales(start, end))
    ):
        daily[stamp.astimezone(ZONE).date()] += value
    actual = sum(daily.values(), Decimal(0))
    return {
        "lines": [
            {
                "variety_id": line.variety_id,
                "quantity": line.quantity,
                "unit_price": amount(line.unit_price),
            }
            for line in db.scalars(select(PlanLine).where(PlanLine.plan_id == saved.id))
        ]
        if saved
        else [],
        "year": year,
        "start_date": start,
        "end_date": end,
        "planned_revenue": amount(target),
        "actual": amount(actual),
        "deviation": amount(actual - target),
        "completion": amount(100 * actual / target) if target else None,
        "dynamics": [
            {"date": day, "revenue": amount(daily[day])} for day in sorted(daily)
        ],
    }


class Line(BaseModel):
    variety_id: int
    quantity: int = Field(gt=0, le=1000000, strict=True)


class Target(BaseModel):
    lines: list[Line] = Field(default_factory=list, max_length=500)

    year: int = Field(ge=1900, le=9998)
    start_date: date
    end_date: date
    planned_revenue: Decimal = Field(ge=0, max_digits=12, decimal_places=2)


@router.put("/plan", dependencies=[Depends(csrf), Depends(once)])
def save_plan(data: Target, db: Session = DB):
    if (
        not data.start_date.year == data.year == data.end_date.year
        or data.start_date > data.end_date
    ):
        raise HTTPException(422, "Укажите период в пределах выбранного года")
    values = data.model_dump(exclude={"lines"})
    lines = []
    if data.lines:
        values["planned_revenue"] = Decimal(0)
        for line in data.lines:
            v = db.get(FlowerVariety, line.variety_id)
            if not v:
                raise HTTPException(422, "Сорт не найден")
            lines.append(
                PlanLine(
                    variety_id=v.id, quantity=line.quantity, unit_price=v.unit_price
                )
            )
            values["planned_revenue"] += v.unit_price * line.quantity
    if not values["planned_revenue"]:
        raise HTTPException(422, "Задайте плановую выручку или количество цветов")
    pid = db.scalar(
        insert(SeasonPlan)
        .values(**values)
        .on_conflict_do_update(index_elements=["year"], set_=values)
        .returning(SeasonPlan.id)
    )
    db.execute(delete(PlanLine).where(PlanLine.plan_id == pid))
    for line in lines:
        line.plan_id = pid
        db.add(line)
    db.commit()
    return plan(data.year, db)


@router.get("/report")
def report(start_date: date, end_date: date, db: Session = DB):
    filters = sales(start_date, end_date)
    count, revenue = db.execute(
        select(func.count(Order.id), func.sum(Order.total)).where(*filters)
    ).one()
    revenue = revenue or Decimal(0)
    rows = {
        v.id: {
            "name": v.name,
            "sold": 0,
            "cut": 0,
            "written_off": 0,
            "revenue": Decimal(0),
        }
        for v in db.scalars(
            select(FlowerVariety).order_by(FlowerVariety.name, FlowerVariety.id)
        )
    }
    for key, qty in db.execute(
        select(CutBatch.variety_id, func.sum(CutBatch.initial_qty))
        .where(CutBatch.cut_date.between(start_date, end_date))
        .group_by(CutBatch.variety_id)
    ):
        rows[key]["cut"] = qty
    for key, qty in db.execute(
        select(CutBatch.variety_id, func.sum(FlowerWriteOff.quantity))
        .join(FlowerWriteOff, FlowerWriteOff.batch_id == CutBatch.id)
        .where(FlowerWriteOff.write_off_date.between(start_date, end_date))
        .group_by(CutBatch.variety_id)
    ):
        rows[key]["written_off"] = qty
    for key, qty, price, discount in db.execute(
        select(
            OrderItemFlower.variety_id,
            OrderItemFlower.quantity,
            OrderItemFlower.unit_price_snapshot,
            Order.discount_percent,
        )
        .select_from(OrderItemFlower)
        .join(OrderItem)
        .join(Order)
        .where(*filters)
    ):
        rows[key]["sold"] += qty
        rows[key]["revenue"] += qty * price * (100 - discount) / 100
    for row in rows.values():
        row["revenue"] = amount(row["revenue"])
    cut = sum(row["cut"] for row in rows.values())
    lost = sum(row["written_off"] for row in rows.values())
    return {
        "start_date": start_date,
        "end_date": end_date,
        "materials": [
            {"name": name, "unit": unit, "quantity": float(qty)}
            for name, unit, qty in db.execute(
                select(
                    Material.name, Material.unit, func.sum(MaterialMovement.quantity)
                )
                .join(MaterialMovement)
                .where(
                    MaterialMovement.operation_kind == "OUT",
                    MaterialMovement.moved_on.between(start_date, end_date),
                )
                .group_by(Material.id)
                .order_by(Material.name, Material.id)
            )
        ],
        "revenue": amount(revenue),
        "orders": count,
        "average_check": amount(revenue / count) if count else 0,
        "sold": sum(row["sold"] for row in rows.values()),
        "cut": cut,
        "written_off": lost,
        "loss_percent": amount(Decimal(100) * lost / cut) if cut else None,
        "rows": [r for r in rows.values() if r["cut"] or r["sold"] or r["written_off"]],
        "plan": plan(start_date.year, db),
    }


def lines(data: dict):
    season = data["plan"]
    return [
        ["Дом пионов · Аналитический отчёт"],
        [f"{data['start_date']:%d.%m.%Y} – {data['end_date']:%d.%m.%Y}"],
        ["Выручка, руб.", "Заказы", "Средний чек, руб.", "Потери, %"],
        [
            data["revenue"],
            data["orders"],
            data["average_check"],
            data["loss_percent"] if data["loss_percent"] is not None else "—",
        ],
        ["Сорт", "Продано", "Срезано", "Списано", "Цветы, руб."],
        *[
            [r[k] for k in ("name", "sold", "cut", "written_off", "revenue")]
            for r in data["rows"]
        ],
        ["Всего, стеблей", data["sold"], data["cut"], data["written_off"], ""],
        ["Материал", "Расход", "Единица", "", ""],
        *[[r["name"], r["quantity"], r["unit"], "", ""] for r in data["materials"]],
        [
            f"План-факт сезона {season['year']}",
            f"{season['start_date']:%d.%m.%Y} – {season['end_date']:%d.%m.%Y}",
            "",
            "",
            "",
        ],
        ["План, руб.", "Факт, руб.", "Отклонение, руб.", "Выполнение, %", ""],
        [
            season["planned_revenue"],
            season["actual"],
            season["deviation"],
            season["completion"] if season["completion"] is not None else "—",
            "",
        ],
    ]


def revenue_chart(season, width=500, height=180):
    monthly: dict[str, float] = defaultdict(float)
    for point in season["dynamics"]:
        monthly[str(point["date"])[:7]] += float(point["revenue"])
    keys = sorted(monthly)
    drawing = Drawing(width, height)
    drawing.add(
        String(
            0,
            height - 12,
            "Динамика выручки, руб.",
            fontName="Kiosk",
            fontSize=11,
            fillColor=colors.HexColor("#38584A"),
        )
    )
    left, bottom, plot_width, plot_height = 48, 26, width - 62, height - 52
    drawing.add(
        ChartLine(
            left,
            bottom,
            left + plot_width,
            bottom,
            strokeColor=colors.HexColor("#c8c3ba"),
        )
    )
    if not keys:
        drawing.add(
            String(
                left,
                bottom + plot_height / 2,
                "Продаж за сезон пока нет",
                fontName="Kiosk",
                fontSize=9,
                fillColor=colors.HexColor("#777a71"),
            )
        )
        return drawing
    highest = max(monthly.values()) or 1
    step = plot_width / len(keys)
    bar = min(34, step * 0.55)
    for index, key in enumerate(keys):
        value = monthly[key]
        height_value = plot_height * value / highest
        x = left + step * index + (step - bar) / 2
        drawing.add(
            Rect(
                x,
                bottom,
                bar,
                height_value,
                fillColor=colors.HexColor("#a8506d"),
                strokeColor=None,
            )
        )
        drawing.add(
            String(
                x + bar / 2,
                bottom - 12,
                key[5:] + "." + key[:4],
                fontName="Kiosk",
                fontSize=8,
                textAnchor="middle",
                fillColor=colors.HexColor("#777a71"),
            )
        )
    drawing.add(
        String(
            left - 6,
            bottom + plot_height - 4,
            f"{highest:,.0f}".replace(",", " "),
            fontName="Kiosk",
            fontSize=8,
            textAnchor="end",
            fillColor=colors.HexColor("#777a71"),
        )
    )
    return drawing


@router.get("/report.xlsx")
def xlsx(start_date: date, end_date: date, db: Session = DB):
    data = report(start_date, end_date, db)
    book = Workbook()
    sheet = book.active
    assert sheet
    sheet.title = "Аналитический отчёт"
    for i, row in enumerate(lines(data), 1):
        for j, value in enumerate(row, 1):
            cell = sheet.cell(i, j, value)
            if isinstance(value, str):
                cell.data_type = "s"
            if i in (1, 3, 5):
                cell.fill = PatternFill("solid", fgColor="38584A")
                cell.font = Font(color="FFFFFF", bold=True)
    for j, width in enumerate((42, 16, 24, 16, 19), 1):
        sheet.column_dimensions[get_column_letter(j)].width = width
    sheet.freeze_panes = "B6"
    season = data["plan"]
    plan_sheet = book.create_sheet("План-факт")
    plan_sheet.append([f"План-факт сезона {season['year']}"])
    plan_sheet.append(
        [
            f"{season['start_date']:%d.%m.%Y} – {season['end_date']:%d.%m.%Y}",
        ]
    )
    plan_sheet.append(["План, руб.", "Факт, руб.", "Отклонение, руб.", "Выполнение, %"])
    plan_sheet.append(
        [
            season["planned_revenue"],
            season["actual"],
            season["deviation"],
            season["completion"] if season["completion"] is not None else "—",
        ]
    )
    plan_sheet.append([])
    plan_sheet.append(["Дата", "Выручка, руб."])
    first_row = plan_sheet.max_row
    for point in season["dynamics"]:
        plan_sheet.append([point["date"], point["revenue"]])
    for j, width in enumerate((16, 20, 18, 16), 1):
        plan_sheet.column_dimensions[get_column_letter(j)].width = width
    for i in (1, 3, 6):
        for cell in plan_sheet[i]:
            cell.fill = PatternFill("solid", fgColor="38584A")
            cell.font = Font(color="FFFFFF", bold=True)
    if season["dynamics"]:
        chart = LineChart()
        chart.title = "Динамика выручки"
        chart.y_axis.title = "руб."
        chart.x_axis.title = "Дата"
        chart.height = 8
        chart.width = 18
        values = Reference(
            plan_sheet,
            min_col=2,
            min_row=first_row,
            max_row=plan_sheet.max_row,
        )
        dates = Reference(
            plan_sheet,
            min_col=1,
            min_row=first_row + 1,
            max_row=plan_sheet.max_row,
        )
        chart.add_data(values, titles_from_data=True)
        chart.set_categories(dates)
        plan_sheet.add_chart(chart, "F4")
    output = io.BytesIO()
    book.save(output)
    return Response(
        output.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=report.xlsx"},
    )


@router.get("/report.pdf")
def pdf(start_date: date, end_date: date, db: Session = DB):
    font = next(
        (
            p
            for p in (
                os.getenv("REPORT_FONT_PATH"),
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "/System/Library/Fonts/Supplemental/Arial.ttf",
            )
            if p and Path(p).is_file()
        ),
        None,
    )
    if not font:
        raise HTTPException(503, "Не найден шрифт для отчёта")
    pdfmetrics.registerFont(TTFont("Kiosk", font))
    output = io.BytesIO()
    doc = SimpleDocTemplate(
        output,
        pagesize=A4,
        leftMargin=32,
        rightMargin=32,
        topMargin=36,
        bottomMargin=36,
        title="Дом пионов · Аналитический отчёт",
    )
    report_data = report(start_date, end_date, db)
    data = lines(report_data)
    from textwrap import fill

    for row in data[5:]:
        if isinstance(row[0], str):
            row[0] = fill(row[0], 22)
    table = Table(data, colWidths=[182, 76, 101, 70, 88], repeatRows=5)
    style = [
        ("FONTNAME", (0, 0), (-1, -1), "Kiosk"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("SPAN", (0, 0), (-1, 0)),
        ("SPAN", (0, 1), (-1, 1)),
        ("FONTSIZE", (0, 0), (0, 0), 15),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        (
            "ROWBACKGROUNDS",
            (0, 5),
            (-1, -1),
            [colors.white, colors.HexColor("#EDF3ED")],
        ),
    ]
    for i in (2, 4):
        style.extend(
            [
                ("BACKGROUND", (0, i), (-1, i), colors.HexColor("#38584A")),
                ("TEXTCOLOR", (0, i), (-1, i), colors.white),
            ]
        )
    plan_head = len(data) - 3
    style.extend(
        [
            ("BACKGROUND", (0, plan_head), (-1, plan_head), colors.HexColor("#38584A")),
            ("TEXTCOLOR", (0, plan_head), (-1, plan_head), colors.white),
        ]
    )
    table.setStyle(TableStyle(style))
    heading = ParagraphStyle(
        "KioskHeading",
        fontName="Kiosk",
        fontSize=12,
        leading=16,
        textColor=colors.HexColor("#38584A"),
        spaceBefore=10,
        spaceAfter=6,
    )
    season = report_data["plan"]
    story = [
        table,
        Spacer(1, 14),
        Paragraph(f"План-факт сезона {season['year']}: динамика выручки", heading),
        revenue_chart(season),
    ]
    doc.build(story)
    return Response(output.getvalue(), media_type="application/pdf")
