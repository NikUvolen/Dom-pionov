"""Basic document output of a saved report dataset."""

from io import BytesIO
from xml.sax.saxutils import escape

from openpyxl import Workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (
    LongTable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    TableStyle,
)

from .exports import _cell, _font


def _heading(column):
    return (
        f"{column['label']}, {column['unit']}"
        if column.get("unit")
        else column["label"]
    )


def _sections(payload):
    yield (
        "Показатели",
        ["Показатель", "Значение", "Единица"],
        [
            [item["label"], item["value"], item.get("unit")]
            for item in payload["metrics"]
        ],
    )
    for table in payload["tables"]:
        columns = table["columns"]
        rows = [*table["rows"]]
        if table.get("totals") is not None:
            rows.append(table["totals"])
        yield (
            table["title"],
            [_heading(c) for c in columns],
            [[row.get(c["key"]) for c in columns] for row in rows],
        )


def snapshot_xlsx(payload: dict) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    for i, (title, headers, rows) in enumerate(_sections(payload), 1):
        ws = wb.create_sheet(f"{i}. {title}"[:31])
        ws.append(headers)
        for row in rows:
            ws.append([_cell(value) for value in row])
        ws.freeze_panes = "B2"
    for i, chart in enumerate(payload["charts"], 1):
        ws = wb.create_sheet(f"График {i}")
        ws.append([chart["title"]])
        ws.append(["Ряд", "Дата или категория", "Значение", "Единица"])
        for series in chart["series"]:
            for point in series["points"]:
                ws.append(
                    [
                        _cell(v)
                        for v in (
                            series["label"],
                            point["x"],
                            point["value"],
                            chart["unit"],
                        )
                    ]
                )
    stream = BytesIO()
    wb.save(stream)
    return stream.getvalue()


def snapshot_pdf(payload: dict) -> bytes:
    font = _font()
    style = ParagraphStyle("report-snapshot", fontName=font, fontSize=8, leading=11)
    header = ParagraphStyle(
        "report-heading", parent=style, fontSize=12, leading=15, spaceAfter=8
    )
    stream = BytesIO()
    doc = SimpleDocTemplate(stream, pagesize=landscape(A4))
    title = (
        "Аналитический отчёт" if payload["type"] == "ANALYTICS" else "Отчёт «План-факт»"
    )
    flow = [Paragraph(title, header)]

    def cell(value):
        return Paragraph(escape("—" if value is None else str(value)), style)

    for label, headings, rows in _sections(payload):
        flow.append(Paragraph(escape(label), header))
        table = LongTable(
            [[cell(x) for x in line] for line in (headings, *rows)],
            colWidths=[doc.width / len(headings)] * len(headings),
            repeatRows=1,
        )
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F2EEE7")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LINEBELOW", (0, 0), (-1, 0), 0.5, colors.grey),
                ]
            )
        )
        flow.extend((table, Spacer(1, 12)))
    doc.build(flow)
    return stream.getvalue()
