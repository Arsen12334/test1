"""Фикстуры + автоматический отчёт в Word (python-docx), как в примере учителя.

Каждый тест помечается маркером @pytest.mark.positive / @pytest.mark.negative.
После прогона создаётся Test_Report.docx со всеми тестами и скриншотами.
"""
import os
from datetime import datetime

import pytest
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from docx.shared import Inches, Pt, RGBColor
from fastapi.testclient import TestClient

import main

REPORT_PATH = "Test_Report.docx"
SHOTS_DIR = "screenshots"
RESULTS = []


@pytest.fixture(autouse=True)
def fresh_db():
    """Перед каждым тестом база возвращается к начальному состоянию."""
    main.seed()
    yield


@pytest.fixture
def client():
    # raise_server_exceptions=False — чтобы 500 приходил как ответ, а не как падение теста
    return TestClient(main.app, raise_server_exceptions=False)


# ------------------------------------------------------------ сбор результатов
@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    if rep.when != "call" and not (rep.when == "setup" and rep.failed):
        return
    kind = "Негативный" if item.get_closest_marker("negative") else "Позитивный"
    doc = (item.function.__doc__ or "").strip().splitlines()
    RESULTS.append({
        "name": item.name,
        "kind": kind,
        "desc": doc[0] if doc else "",
        "ok": rep.passed,
    })


# ------------------------------------------------------------ генерация docx
def _shade(cell, color):
    cell._tc.get_or_add_tcPr().append(parse_xml(r'<w:shd {} w:fill="{}"/>'.format(nsdecls("w"), color)))


def pytest_sessionfinish(session, exitstatus):
    if not RESULTS:
        return
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Arial"
    style.font.size = Pt(11)

    t = doc.add_paragraph()
    r = t.add_run("Отчёт об автоматическом тестировании")
    r.bold = True
    r.font.size = Pt(18)
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER

    passed = sum(1 for x in RESULTS if x["ok"])
    total = len(RESULTS)
    meta = doc.add_paragraph()
    meta.add_run("Проект: ").bold = True
    meta.add_run("Movies API (FastAPI)\n")
    meta.add_run("Дата: ").bold = True
    meta.add_run(datetime.now().strftime("%d.%m.%Y %H:%M") + "\n")
    meta.add_run("Итого: ").bold = True
    res = meta.add_run(f"{passed} из {total} тестов пройдено")
    res.bold = True
    res.font.color.rgb = RGBColor(46, 204, 113) if passed == total else RGBColor(231, 76, 60)

    # --- таблица тестов
    doc.add_heading("1. Результаты тестов", level=1)
    table = doc.add_table(rows=1, cols=5)
    table.style = "Table Grid"
    for i, h in enumerate(["№", "Название теста", "Тип", "Что проверяет", "Результат"]):
        c = table.rows[0].cells[i]
        c.text = h
        c.paragraphs[0].runs[0].bold = True
        c.paragraphs[0].runs[0].font.color.rgb = RGBColor(255, 255, 255)
        _shade(c, "2980B9")
    for n, x in enumerate(RESULTS, 1):
        cells = table.add_row().cells
        cells[0].text = str(n)
        cells[1].text = x["name"]
        cells[2].text = x["kind"]
        cells[3].text = x["desc"]
        cells[4].text = "Успешно" if x["ok"] else "Ошибка!"
        _shade(cells[4], "D5F5E3" if x["ok"] else "FADBD8")

    # --- скриншоты LIST / DETAIL
    doc.add_heading("2. Скриншоты LIST / DETAIL", level=1)
    shots = [
        ("list.png", "LIST — GET /movies (список фильмов)"),
        ("detail.png", "DETAIL — GET /movies/{id} (один фильм)"),
        ("not_found.png", "Обработка ошибки 404"),
    ]
    found = False
    for fname, caption in shots:
        path = os.path.join(SHOTS_DIR, fname)
        if os.path.exists(path):
            found = True
            doc.add_paragraph(caption).runs[0].bold = True
            doc.add_picture(path, width=Inches(6))
    if not found:
        doc.add_paragraph("Скриншоты не найдены. Положите list.png, detail.png в папку screenshots/ "
                          "и запустите тесты снова.")

    doc.save(REPORT_PATH)
    print(f"\n[отчёт] сохранён: {REPORT_PATH}")
