"""Report documents built from one persisted report snapshot."""

from collections import OrderedDict
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.drawing.line import LineProperties
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    Flowable,
    LongTable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    TableStyle,
)

from .exports import _cell, _font

PALETTE = ("657359", "B67B89", "807269", "6A7895", "AA8060", "7B6080")


def _pdf_text(value, unit: str | None = None) -> str:
    if value is None or value == "":
        return "—"
    if isinstance(value, str):
        text = value.strip()
        if len(text) == 10 and text[4] == "-" and text[7] == "-":
            try:
                return date.fromisoformat(text).strftime("%d.%m.%Y")
            except ValueError:
                pass
    else:
        text = str(value)
    if (unit == "₽" or (isinstance(value, str) and "." in text)) and not isinstance(
        value, bool
    ):
        num = _decimal_or_none(text)
        if num is not None:
            if unit == "₽":
                return str(num.quantize(Decimal(".01")))
            return "0" if num == 0 else format(num.normalize(), "f")
    return text.replace("₽", "руб.")


def _heading(column):
    return (
        f"{column['label']}, {column['unit']}"
        if column.get("unit")
        else column["label"]
    )


def _sections(payload):
    if payload.get("metrics"):
        yield (
            "Показатели",
            ["Показатель", "Значение", "Единица"],
            [
                [item["label"], item["value"], item.get("unit")]
                for item in payload["metrics"]
            ],
            False,
            [item.get("key") for item in payload["metrics"]],
            [{"key": "label"}, {"key": "value"}, {"key": "unit"}],
        )
    for table in payload["tables"]:
        columns = table["columns"]
        rows = [*table["rows"]]
        has_totals = table.get("totals") is not None
        if has_totals:
            rows.append(table["totals"])
        yield (
            table["title"],
            [_heading(c) for c in columns],
            [[row.get(c["key"]) for c in columns] for row in rows],
            has_totals,
            None,
            columns,
        )


def _metadata(payload):
    generated = payload.get("generated_at")
    if generated:
        try:
            generated = (
                datetime.fromisoformat(generated)
                .astimezone(ZoneInfo("Asia/Irkutsk"))
                .strftime("%d.%m.%Y %H:%M")
            )
        except ValueError, TypeError:
            pass
    period = payload.get("period_label")
    if not period:
        filters = payload.get("filters", {})
        period = " — ".join(
            _pdf_text(v) for v in (filters.get("start"), filters.get("end")) if v
        )
        if not period and filters.get("as_of"):
            period = "На " + _pdf_text(filters["as_of"])
    return [
        ("Хозяйство", "Дом пионов"),
        (
            "Отчёт",
            "Аналитический отчёт"
            if payload["type"] == "ANALYTICS"
            else "Отчёт «План-факт»",
        ),
        ("Период", period or "—"),
        ("Дата формирования", generated or "—"),
        *[
            (entry["label"], entry.get("value"))
            for entry in payload.get("document_parameters", [])
        ],
    ]


def _categories(chart):
    categories = OrderedDict()
    for line in chart["series"]:
        for point in line["points"]:
            categories.setdefault(str(point["x"]), None)
    if any(line["style"] != "bar" for line in chart["series"]):
        keys = list(categories)
        if all(k.isdigit() for k in keys):
            return sorted(keys, key=int)
        return sorted(keys)
    return list(categories)


def _values(chart, categories):
    result = []
    for line in chart["series"]:
        lookup = {str(point["x"]): point["value"] for point in line["points"]}
        result.append([lookup.get(category) for category in categories])
    return result


def _numeric(value):
    if value is None or value == "":
        return None
    try:
        number = Decimal(str(value))
        if not number.is_finite():
            raise ValueError
        return float(number)
    except Exception as exc:
        raise ValueError("Недопустимое значение графика") from exc


def _decimal_or_none(value) -> Decimal | None:
    if value is None or value == "" or isinstance(value, bool):
        return None
    try:
        num = Decimal(str(value))
        return num if num.is_finite() else None
    except InvalidOperation, ValueError:
        return None


def _series_hex(index: int, style: str) -> str:
    if style == "target":
        return "9C9993"
    if style == "forecast":
        return "BD8291"
    return PALETTE[index % len(PALETTE)]


def _truncate(text: str, font: str, size: float, max_width: float) -> str:
    if stringWidth(text, font, size) <= max_width:
        return text
    trimmed = text
    while len(trimmed) > 1 and stringWidth(trimmed + "…", font, size) > max_width:
        trimmed = trimmed[:-1]
    return trimmed + "…" if trimmed != text else text


def _tick_label(value: float) -> str:
    if abs(value - round(value)) < 1e-6:
        return f"{round(value):,}".replace(",", " ")
    return f"{value:,.2f}".replace(",", " ")


class ReportChart(Flowable):
    def __init__(self, chart, categories, width, font):
        super().__init__()
        self.chart = chart
        self.categories = categories
        self.width = width
        self.height = 222 + 12 * max(0, (len(chart["series"]) - 1) // 3)
        self.font = font

    def draw(self):
        canvas = self.canv
        x0, y0 = 58, 56
        width, height = self.width - 70, 128
        values = _values(self.chart, self.categories)
        numbers = [
            _numeric(point["value"])
            for line in self.chart["series"]
            for point in line["points"]
            if point.get("value") is not None
        ]
        if not numbers or not self.categories:
            canvas.setFont(self.font, 8)
            canvas.drawString(x0, y0 + height / 2, "Нет данных")
            return
        low, high = min(0, *numbers), max(0, *numbers)
        if low == high:
            high = low + 1
        span = high - low
        slot = width / max(len(self.categories), 1)
        forecast = next(
            (line for line in self.chart["series"] if line["style"] == "forecast"),
            None,
        )
        if forecast and len(forecast["points"]) > 1:
            upcoming = {str(point["x"]) for point in forecast["points"]}
            indices = [
                i for i, label in enumerate(self.categories) if label in upcoming
            ]
            if indices:
                canvas.setFillColor(colors.HexColor("#F8F0F1"))
                canvas.rect(
                    x0 + (indices[0] + 0.5) * slot,
                    y0,
                    (indices[-1] - indices[0]) * slot,
                    height,
                    stroke=0,
                    fill=1,
                )
        canvas.setFont(self.font, 7)
        canvas.setFillColor(colors.HexColor("#6E625B"))
        for step in range(5):
            value = low + span * step / 4
            y = y0 + height * step / 4
            canvas.setStrokeColor(colors.HexColor("#DFD3CA"))
            canvas.setLineWidth(0.35)
            canvas.line(x0, y, x0 + width, y)
            canvas.drawRightString(x0 - 5, y - 2, _tick_label(value))
        canvas.drawString(x0, y0 + height + 8, _pdf_text(self.chart.get("unit") or ""))
        zero = y0 + height * (-low) / span
        count = len(self.categories)
        bar_indices = [
            i for i, line in enumerate(self.chart["series"]) if line["style"] == "bar"
        ]
        legend_col_width = width / 3
        for i, (line, row) in enumerate(zip(self.chart["series"], values, strict=True)):
            hex_color = "#" + _series_hex(i, line["style"])
            canvas.setFillColor(colors.HexColor(hex_color))
            canvas.setStrokeColor(colors.HexColor(hex_color))
            if line["style"] == "bar":
                bw = min(20, slot * 0.75 / max(len(bar_indices), 1))
                offset = bar_indices.index(i) - (len(bar_indices) - 1) / 2
                for j, value in enumerate(row):
                    number = _numeric(value)
                    if number is not None:
                        y = y0 + height * (number - low) / span
                        canvas.rect(
                            x0 + slot * (j + 0.5) + offset * bw - bw / 2,
                            min(y, zero),
                            bw,
                            abs(y - zero),
                            fill=1,
                            stroke=0,
                        )
            else:
                canvas.setLineWidth(1.35)
                if line["style"] == "forecast":
                    canvas.setDash(4, 2)
                else:
                    canvas.setDash()
                coords = [
                    (
                        x0 + slot * (j + 0.5),
                        y0 + height * (number - low) / span,
                    )
                    if (number := _numeric(value)) is not None
                    else None
                    for j, value in enumerate(row)
                ]
                for idx, point in enumerate(coords):
                    if point is None:
                        continue
                    prev = coords[idx - 1] if idx > 0 else None
                    nxt = coords[idx + 1] if idx + 1 < len(coords) else None
                    if prev is not None:
                        canvas.line(*prev, *point)
                    elif nxt is None:
                        canvas.circle(point[0], point[1], 2.2, fill=1, stroke=0)
                canvas.setDash()

            legend_x = x0 + (i % 3) * legend_col_width
            legend_y = self.height - 12 - (i // 3) * 12
            if line["style"] == "bar":
                canvas.rect(legend_x, legend_y - 0.5, 9, 6, fill=1, stroke=0)
            else:
                canvas.setLineWidth(1.5)
                if line["style"] == "forecast":
                    canvas.setDash(3, 2)
                else:
                    canvas.setDash()
                canvas.line(legend_x, legend_y + 2.5, legend_x + 12, legend_y + 2.5)
                canvas.setDash()
            canvas.setFillColor(colors.HexColor("#493B36"))
            canvas.setFont(self.font, 7)
            label_text = _truncate(
                _pdf_text(line["label"]), self.font, 7, legend_col_width - 20
            )
            canvas.drawString(legend_x + 15, legend_y, label_text)

        canvas.setFillColor(colors.HexColor("#493B36"))
        canvas.setFont(self.font, 6)
        for j, label in enumerate(self.categories):
            if count > 12 and j % max(1, count // 8):
                continue
            available = min(85, max(24, slot * 0.9))
            text = _truncate(_pdf_text(label), self.font, 6, available)
            canvas.drawCentredString(x0 + slot * (j + 0.5), y0 - 12, text)


def _format_sheet_cell(cell, unit: str | None = None):
    if cell.is_date:
        cell.number_format = "dd.mm.yyyy"
    elif cell.data_type == "n":
        if unit == "₽":
            cell.number_format = '#,##0.00 "₽"'
        elif unit == "%":
            cell.number_format = '0.00"%"'
        elif unit is not None:
            cell.number_format = "#,##0.####"


def _deviation_font(value) -> Font | None:
    num = _decimal_or_none(value)
    if num is None or num == 0:
        return None
    return Font(color="657359" if num > 0 else "922D32")


def snapshot_xlsx(payload: dict) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Параметры"
    ws.append(["Параметр", "Значение"])
    for row in _metadata(payload):
        ws.append([_cell(v) for v in row])
    ws.freeze_panes = "A2"

    totals_fill = PatternFill("solid", fgColor="F8F3ED")
    totals_border = Border(top=Side(style="thin", color="8E6059"))

    for i, (
        title,
        headers,
        rows,
        has_totals,
        metric_keys,
        columns,
    ) in enumerate(_sections(payload), 1):
        ws = wb.create_sheet(f"{i}. {title}"[:31])
        ws.append(headers)
        for index, row in enumerate(rows, 2):
            ws.append([_cell(value) for value in row])
            if metric_keys is not None:
                _format_sheet_cell(ws.cell(index, 2), row[2])
                if metric_keys[index - 2] in (
                    "deviation",
                    "forecast_deviation",
                ):
                    font = _deviation_font(row[1])
                    if font:
                        ws.cell(index, 2).font = font
            else:
                for col, field in enumerate(columns, 1):
                    cell = ws.cell(index, col)
                    _format_sheet_cell(cell, field.get("unit"))
                    if field["key"] == "deviation":
                        font = _deviation_font(row[col - 1])
                        if font:
                            cell.font = font
        if has_totals and rows:
            last_row = len(rows) + 1
            for col in range(1, len(headers) + 1):
                cell = ws.cell(last_row, col)
                cell.fill = totals_fill
                cell.border = totals_border
                existing_color = (
                    cell.font.color if cell.font and cell.font.color else "493B36"
                )
                cell.font = Font(bold=True, color=existing_color)
        ws.freeze_panes = "B2"
        ws.auto_filter.ref = ws.dimensions

    for i, chart in enumerate(payload["charts"], 1):
        ws = wb.create_sheet(f"График {i}")
        ws.append([chart["title"]])
        categories = _categories(chart)
        ws.append(["Дата или категория", *[line["label"] for line in chart["series"]]])
        values = _values(chart, categories)
        for idx, category in enumerate(categories):
            ws.append([_cell(category), *[_numeric(row[idx]) for row in values]])
            _format_sheet_cell(ws.cell(idx + 3, 1))
            for col in range(2, len(values) + 2):
                _format_sheet_cell(ws.cell(idx + 3, col), chart.get("unit"))
        for style in ("bar", "line"):
            indexes = [
                j
                for j, line in enumerate(chart["series"], 2)
                if (line["style"] == "bar") == (style == "bar")
            ]
            if not indexes or not categories:
                continue
            graphic = BarChart() if style == "bar" else LineChart()
            graphic.title = chart["title"]
            graphic.y_axis.title = chart.get("unit") or ""
            graphic.x_axis.title = "Дата или категория"
            graphic.x_axis.tickLblSkip = max(1, len(categories) // 12)
            graphic.width, graphic.height = 24, 12
            for column in indexes:
                graphic.add_data(
                    Reference(
                        ws, min_col=column, min_row=2, max_row=len(categories) + 2
                    ),
                    titles_from_data=True,
                )
                source = chart["series"][column - 2]
                fill_hex = _series_hex(column - 2, source["style"])
                graphic.series[-1].graphicalProperties = GraphicalProperties(
                    ln=LineProperties(
                        solidFill=fill_hex,
                        prstDash="dash" if source["style"] == "forecast" else "solid",
                    ),
                    solidFill=fill_hex,
                )
            graphic.set_categories(
                Reference(ws, min_col=1, min_row=3, max_row=len(categories) + 2)
            )
            ws.add_chart(
                graphic,
                "A"
                + str(
                    len(categories)
                    + 5
                    + (
                        25
                        if style == "line" and len(indexes) != len(chart["series"])
                        else 0
                    )
                ),
            )

    for ws in wb:
        for cell in ws[1]:
            cell.font = Font(bold=True, color="493B36")
            cell.fill = PatternFill("solid", fgColor="F2EEE7")
        for col_cells in ws.columns:
            letter = get_column_letter(col_cells[0].column)
            longest = max(
                (len(str(cell.value or "")) for cell in col_cells),
                default=14,
            )
            ws.column_dimensions[letter].width = min(44, max(16, longest + 4))
        for row in ws:
            for cell in row:
                cell.alignment = Alignment(vertical="top", wrap_text=True)

    stream = BytesIO()
    wb.save(stream)
    return stream.getvalue()


def _column_widths(headings, rows, total_width: float) -> list[float]:
    count = len(headings)
    if count == 0:
        return []
    weights = []
    for idx, heading in enumerate(headings):
        sample = [len(_pdf_text(heading)), *(len(_pdf_text(r[idx])) for r in rows[:40])]
        weights.append(max(6, min(28, max(sample))))
    total = sum(weights) or count
    raw = [total_width * w / total for w in weights]
    min_w = min(44.0, total_width / count)
    clamped = [max(min_w, w) for w in raw]
    scale = total_width / sum(clamped)
    return [w * scale for w in clamped]


def snapshot_pdf(payload: dict) -> bytes:
    font = _font()
    style = ParagraphStyle(
        "report-snapshot", fontName=font, fontSize=8, leading=11, splitLongWords=True
    )
    compact = ParagraphStyle(
        "report-compact", parent=style, fontSize=7, leading=9.5, splitLongWords=True
    )
    header = ParagraphStyle(
        "report-heading",
        parent=style,
        fontSize=12,
        leading=16,
        spaceBefore=12,
        spaceAfter=7,
        keepWithNext=True,
    )
    title = ParagraphStyle("report-title", parent=header, fontSize=17, leading=22)
    stream = BytesIO()
    doc = SimpleDocTemplate(
        stream,
        pagesize=A4,
        leftMargin=38,
        rightMargin=38,
        topMargin=40,
        bottomMargin=40,
    )
    metadata = _metadata(payload)
    flow = [
        Paragraph("Дом пионов", title),
        Paragraph(escape(_pdf_text(metadata[1][1])), header),
    ]

    def cell(
        value, cell_style=style, color_hex: str | None = None, unit: str | None = None
    ):
        text = escape(_pdf_text(value, unit=unit))
        if color_hex:
            text = f'<font color="#{color_hex}">{text}</font>'
        return Paragraph(text, cell_style)

    for label, value in metadata[2:]:
        flow.append(
            Paragraph(
                f"<b>{escape(_pdf_text(label))}:</b> {escape(_pdf_text(value))}",
                style,
            )
        )
    flow.append(Spacer(1, 8))
    sections = list(_sections(payload))
    charts_drawn = False

    def append_charts():
        nonlocal charts_drawn
        if charts_drawn:
            return
        charts_drawn = True
        for item in payload["charts"]:
            cats = _categories(item)
            batches = (
                [cats[n : n + 9] for n in range(0, len(cats), 9)]
                if all(s["style"] == "bar" for s in item["series"])
                else [cats]
            )
            for batch in batches or [[]]:
                flow.extend(
                    [
                        Paragraph(escape(_pdf_text(item["title"])), header),
                        ReportChart(item, batch, doc.width, font),
                        Spacer(1, 8),
                    ]
                )

    for (
        label,
        headings,
        rows,
        has_totals,
        metric_keys,
        columns,
    ) in sections:
        if metric_keys is None:
            append_charts()
        flow.append(Paragraph(escape(_pdf_text(label)), header))
        if not headings:
            continue
        cell_style = compact if len(headings) >= 7 else style
        table_rows = [[cell(x, cell_style) for x in headings]]
        for r_idx, line in enumerate(rows):
            rendered = []
            for c_idx, x in enumerate(line):
                color_hex = None
                cell_unit = None
                if metric_keys is not None and c_idx == 1 and len(line) > 2:
                    cell_unit = line[2]
                elif metric_keys is None and c_idx < len(columns):
                    cell_unit = columns[c_idx].get("unit")
                if (
                    metric_keys is not None
                    and c_idx == 1
                    and metric_keys[r_idx] in ("deviation", "forecast_deviation")
                ) or (
                    metric_keys is None
                    and c_idx < len(columns)
                    and columns[c_idx].get("key") == "deviation"
                ):
                    num = _decimal_or_none(x)
                    if num is not None and num != 0:
                        color_hex = "657359" if num > 0 else "922D32"
                rendered.append(cell(x, cell_style, color_hex, unit=cell_unit))
            table_rows.append(rendered)
        table = LongTable(
            table_rows,
            colWidths=_column_widths(headings, rows, doc.width),
            repeatRows=1,
        )
        pad = 3 if len(headings) >= 7 else 5
        table_styles = [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F2EEE7")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), pad),
            ("RIGHTPADDING", (0, 0), (-1, -1), pad),
            ("LINEBELOW", (0, 0), (-1, 0), 0.5, colors.grey),
        ]
        if has_totals and rows:
            table_styles.extend(
                [
                    ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#F8F3ED")),
                    ("LINEABOVE", (0, -1), (-1, -1), 0.75, colors.HexColor("#8E6059")),
                ]
            )
        table.setStyle(TableStyle(table_styles))
        flow.extend((table, Spacer(1, 12)))
    append_charts()

    def footer(canvas, document):
        canvas.setFont(font, 8)
        canvas.drawRightString(A4[0] - 38, 20, f"Страница {document.page}")

    def deterministic_canvas(*args, **kwargs):
        kwargs["invariant"] = 1
        return Canvas(*args, **kwargs)

    doc.build(
        flow, onFirstPage=footer, onLaterPages=footer, canvasmaker=deterministic_canvas
    )
    return stream.getvalue()
