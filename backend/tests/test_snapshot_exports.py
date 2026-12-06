from io import BytesIO

from openpyxl import load_workbook
from pypdf import PdfReader

from backend.app.extensions.snapshot_exports import snapshot_pdf, snapshot_xlsx


def fixture():
    return {
        "type": "PLAN_ACTUAL",
        "generated_at": "2026-06-02T05:00:00+00:00",
        "period_label": "01.06.2026 – 30.06.2026",
        "document_parameters": [{"label": "Сезон", "value": "2026"}],
        "metrics": [
            {"key": "plan", "label": "План на сезон", "value": "12345.50", "unit": "₽"},
            {
                "key": "deviation",
                "label": "Отклонение от плана",
                "value": "-500.00",
                "unit": "₽",
            },
            {
                "key": "execution_percent",
                "label": "Выполнение плана",
                "value": "95.95",
                "unit": "%",
            },
        ],
        "tables": [
            {
                "title": "Отклонения по сортам",
                "columns": [
                    {"key": "name", "label": "Сорт", "unit": None},
                    {"key": "value", "label": "Факт", "unit": "₽"},
                    {"key": "deviation", "label": "Отклонение", "unit": "₽"},
                ],
                "rows": [
                    {"name": "Пион " + str(i), "value": "12.50", "deviation": "-10.00"}
                    for i in range(50)
                ],
                "totals": {"name": "Итого", "value": "625.00", "deviation": "-500.00"},
            }
        ],
        "charts": [
            {
                "title": "План, факт и прогноз",
                "unit": "₽",
                "series": [
                    {
                        "label": "Факт",
                        "style": "line",
                        "points": [
                            {"x": "2026-06-01", "value": "100"},
                            {"x": "2026-06-02", "value": "200"},
                        ],
                    },
                    {
                        "label": "Цель сезона",
                        "style": "target",
                        "points": [
                            {"x": "2026-06-01", "value": "300"},
                            {"x": "2026-06-02", "value": "300"},
                            {"x": "2026-06-03", "value": "300"},
                        ],
                    },
                    {
                        "label": "Прогноз",
                        "style": "forecast",
                        "points": [
                            {"x": "2026-06-02", "value": "200"},
                            {"x": "2026-06-03", "value": "300"},
                        ],
                    },
                ],
            }
        ],
    }


def test_exports_share_values_and_pdf_is_stable():
    payload = fixture()
    result = snapshot_pdf(payload)
    assert result == snapshot_pdf(payload)
    pdf = PdfReader(BytesIO(result))
    assert len(pdf.pages) >= 2
    assert all(abs(float(p.mediabox.width) - 595.28) < 1 for p in pdf.pages)
    content = "\n".join(p.extract_text() for p in pdf.pages)
    for expected in [
        "Дом пионов",
        "План-факт",
        "01.06.2026 – 30.06.2026",
        "12345.50",
        "План, факт и прогноз",
        "Итого",
        "625.00",
        "руб.",
        "01.06.2026",
        "Страница 1",
    ]:
        assert expected in content
    assert "₽" not in content
    assert "\u2610" not in content

    book = load_workbook(BytesIO(snapshot_xlsx(payload)))
    assert book["Параметры"]["A1"].value == "Параметр"
    assert book["Параметры"]["B2"].value == "Дом пионов"
    assert book["1. Показатели"]["B2"].value == 12345.5
    assert "₽" in book["1. Показатели"]["B2"].number_format
    assert "%" in book["1. Показатели"]["B4"].number_format
    assert book["2. Отклонения по сортам"]["B52"].value == 625
    assert book["2. Отклонения по сортам"]["B52"].font.bold is True
    assert book["График 1"]._charts
    assert book["График 1"]["B3"].value == 100


def test_single_day_chart_and_wide_materials_table_render_cleanly():
    payload = {
        "type": "ANALYTICS",
        "generated_at": "2026-06-01T10:00:00+08:00",
        "period_label": "01.06.2026 – 01.06.2026",
        "document_parameters": [
            {"label": "Вид отчёта", "value": "Расходные материалы"},
            {"label": "Цена", "value": "50 ₽"},
        ],
        "metrics": [
            {
                "key": "material_cost",
                "label": "Учётная стоимость расхода",
                "value": "150.00",
                "unit": "₽",
            },
        ],
        "tables": [
            {
                "title": "Расходные материалы",
                "columns": [
                    {"key": "name", "label": "Материал", "unit": None},
                    {"key": "unit", "label": "Единица", "unit": None},
                    {"key": "opening", "label": "На начало", "unit": None},
                    {"key": "received", "label": "Поступило", "unit": None},
                    {"key": "consumed", "label": "Израсходовано", "unit": None},
                    {"key": "adjustment", "label": "Прочее", "unit": None},
                    {"key": "closing", "label": "На конец", "unit": None},
                    {"key": "reserved", "label": "Резерв", "unit": None},
                    {"key": "available", "label": "Доступно", "unit": None},
                    {"key": "spent", "label": "Стоимость", "unit": "₽"},
                ],
                "rows": [
                    {
                        "name": "Лавандовая лента",
                        "unit": "м",
                        "opening": "0.0000",
                        "received": "12.0000",
                        "consumed": "3.0000",
                        "adjustment": "0.0000",
                        "closing": "9.0000",
                        "reserved": "0.0000",
                        "available": "9.0000",
                        "spent": "19.50000000",
                    }
                ],
                "totals": {
                    "name": "Итого",
                    "unit": "м",
                    "opening": "0.0000",
                    "received": "12.0000",
                    "consumed": "3.0000",
                    "adjustment": "0.0000",
                    "closing": "9.0000",
                    "reserved": "0.0000",
                    "available": "9.0000",
                    "spent": "19.50000000",
                },
            }
        ],
        "charts": [
            {
                "title": "Выручка нарастающим итогом",
                "unit": "₽",
                "series": [
                    {
                        "label": "Выручка",
                        "style": "line",
                        "points": [{"x": "2026-06-01", "value": "1200"}],
                    }
                ],
            }
        ],
    }
    pdf = PdfReader(BytesIO(snapshot_pdf(payload)))
    text = "\n".join(p.extract_text() for p in pdf.pages)
    assert "Дом пионов" in text
    assert "Лавандовая лента" in text
    assert "50 руб." in text
    assert "19.50" in text
    assert "0.0000" not in text
    assert "19.50000000" not in text
    assert "₽" not in text
    book = load_workbook(BytesIO(snapshot_xlsx(payload)))
    assert book["2. Расходные материалы"]["J3"].value == 19.5
    assert book["График 1"]._charts


def test_empty_metrics_omits_blank_metrics_section_and_keeps_charts():
    payload = {
        "type": "ANALYTICS",
        "generated_at": "2026-06-01T10:00:00+08:00",
        "period_label": "Сезоны 2023, 2024",
        "document_parameters": [{"label": "Показатель", "value": "Выручка от цветов"}],
        "metrics": [],
        "tables": [
            {
                "title": "Сравнение с предыдущим выбранным сезоном",
                "columns": [
                    {"key": "year", "label": "Сезон", "unit": None},
                    {"key": "actual", "label": "Накоплено", "unit": "₽"},
                ],
                "rows": [
                    {"year": "2023", "actual": "100.00"},
                    {"year": "2024", "actual": "150.00"},
                ],
                "totals": None,
            }
        ],
        "charts": [
            {
                "title": "Накопленная выручка от цветов",
                "unit": "₽",
                "series": [
                    {
                        "label": "2023",
                        "style": "line",
                        "points": [{"x": 1, "value": "100"}],
                    },
                    {
                        "label": "2024",
                        "style": "line",
                        "points": [{"x": 1, "value": "150"}],
                    },
                ],
            }
        ],
    }
    pdf_text = "\n".join(
        p.extract_text() for p in PdfReader(BytesIO(snapshot_pdf(payload))).pages
    )
    assert "Показатели" not in pdf_text
    assert "Накопленная выручка от цветов" in pdf_text
    assert "Сравнение с предыдущим выбранным сезоном" in pdf_text
    book = load_workbook(BytesIO(snapshot_xlsx(payload)))
    assert "1. Показатели" not in book.sheetnames
    sheet_name = "1. Сравнение с предыдущим выбранным сезоном"[:31]
    assert book[sheet_name]["B3"].value == 150
    assert book["График 1"]._charts
