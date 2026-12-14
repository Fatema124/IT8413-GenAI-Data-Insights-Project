"""Enhancement 3: the one-page brief for managers (src/dashboard/brief.py) and its measurement
(scripts/measure_brief.py).

No Gemini call and no Streamlit: answers are built by hand from src/qa/engine.py's Answer, as the app stores them.
"""
from __future__ import annotations

import csv
from pathlib import Path

import pandas as pd
import pytest

from scripts import measure_brief as M
from src.dashboard import brief as B
from src.dashboard import report as R
from src.pipeline import analytics as A
from src.pipeline import config
from src.pipeline.run import build
from src.qa.engine import Answer, ToolCall
from tests.fixtures import make_all

T = pd.Timestamp
SRC = config.REPO_ROOT / "src" / "dashboard"


@pytest.fixture(scope="module")
def data(tmp_path_factory):
    return build(make_all(tmp_path_factory.mktemp("raw")))


@pytest.fixture
def filt():
    return A.Filters(T("2024-09-01"), T("2026-08-01"), ["0", "01", "04"], "National", "yoy")


def passage(pid, cite, lang="en", text="The supplier shall display the price of every good.", status=""):
    return {"id": pid, "citation": cite, "language": lang, "text": text, "status": status}


def answer(**kw) -> Answer:
    base = dict(
        question="How much did food prices rise, and what must shops display?",
        answer=("Food prices rose **8.2%** [Dataset 1, code 01, 2026-08].\n"
                "- Prices must be shown in dinars [Law 35/2012 (EN), Article 7 (p. 5)]\n"
                "- Arabic labels are required [MO 51/2007, Article 3 (p. 2)]\n"
                "- Again, prices in dinars [Law 35/2012 (EN),  Article 7 (p. 5)]"),
        status="answered",
        tool_calls=[
            ToolCall("get_change", {"category": "food"}, {"status": "ok", "name": "Food", "population": "National",
                                                          "period": "2026-08", "display": "+8.2%",
                                                          "sources": "Dataset 1"}),
            ToolCall("search_documents", {"query": "display prices"}, {"status": "ok", "passages": [
                passage("d4-7", "Law 35/2012 (EN), Article 7 (p. 5)", status="amended"),
                passage("d7-3", "MO 51/2007, Article 3 (p. 2)", lang="ar", text="يجب على التاجر أن يعلن عن السعر"),
                passage("d4-7", "Law 35/2012 (EN), Article 7 (p. 5)")]}),          # the same passage twice
        ],
        tokens={"prompt": 3000, "output": 100, "total": 3100}, latency_s=3.25)
    base.update(kw)
    return Answer(**base)


# ---------------------------------------------------------------- the brief keeps what the report says
def test_the_brief_has_the_reports_figures_findings_and_sources(data, filt):
    ans = answer()
    row = M.compare(R.build(data, filt, answer=ans), B.build(data, filt, answer=ans), ans)
    assert row["figures_compared"] == 3 * len(B.COLUMNS) and row["figures_identical"] == row["figures_compared"]
    assert row["findings_in_report"] > 0 and row["findings_in_brief"] == row["findings_in_report"]
    assert row["citations_in_report"] == 2 and row["citations_in_brief"] == 2        # each passage once
    assert (row["inline_citations"], row["inline_citations_in_brief"], row["answer_unchanged"]) == (3, 3, 1)
    assert row["words_brief"] < row["words_report"]


def test_the_brief_leaves_out_what_a_manager_does_not_read(data, filt):
    page = B.build(data, filt, answer=answer())
    assert "Price level" not in page and "vs April 2019" not in page               # index levels stay in the report
    assert "يجب على التاجر" not in page and "display the price of every good" not in page   # passages: cited, not quoted
    assert "How the figures were worked out" not in page and "Model and settings" not in page and "<svg" not in page
    assert "MO 51/2007, Article 3 (p. 2)" in page and "Law 35/2012 (EN), Article 7 (p. 5) · changed by Law No. 28" in page
    assert "Data:</b> Dataset 1" in page


def test_the_licence_statement_and_the_own_analysis_label_are_on_the_page(data, filt):
    # The brief is the page most likely to be sent on, so it carries what the licence asks for (docs/sources.md).
    page = B.build(data, filt)
    assert R.esc(config.ATTRIBUTION) in page and R.esc(config.OWN_ANALYSIS_NOTE) in page
    assert "Before quoting a figure in a public reply" in page
    assert "Not legal advice" not in page                                            # no law cited here
    assert "Not legal advice" in B.build(data, filt, answer=answer())


def test_citations_are_numbered_and_no_other_word_changes():
    text, refs = B.numbered("A [Law 35/2012 (EN), Art. 7] then B [Dataset 1, code 01, 2026-08], "
                            "again [Law 35/2012 (EN),  Art. 7] and [sic] stays")
    assert text == "A [1] then B [2], again [1] and [sic] stays"                      # no number inside: not a citation
    assert refs == ["Law 35/2012 (EN), Art. 7", "Dataset 1, code 01, 2026-08"]
    assert B.restore(text, refs) == ("A [Law 35/2012 (EN), Art. 7] then B [Dataset 1, code 01, 2026-08], "
                                     "again [Law 35/2012 (EN), Art. 7] and [sic] stays")
    assert B.numbered("No citation here.") == ("No citation here.", [])


def test_the_numbered_sources_are_on_the_page_in_order(data, filt):
    page = B.build(data, filt, answer=answer())
    assert "<sup class='ref'>[1]</sup>" in page and "<sup class='ref'>[3]</sup>" in page
    order = [page.index(f"<li class='src'>{R.esc(s)}</li>") for s in
             ("Dataset 1, code 01, 2026-08", "Law 35/2012 (EN), Article 7 (p. 5)", "MO 51/2007, Article 3 (p. 2)")]
    assert order == sorted(order)


# ---------------------------------------------------------------- every kind of answer
def test_without_a_question_the_brief_has_no_question_section(data, filt):
    page = B.build(data, filt)
    assert "The question asked" not in page and "Key figures" in page and "The headline" in page


def test_after_an_error_or_a_decline_the_brief_says_so(data, filt):
    err = B.build(data, filt, answer=answer(status="error", answer="The model is busy.", tool_calls=[]))
    assert "could not be answered, so it is not in this brief" in err and "The model is busy" not in err
    dec = B.build(data, filt, answer=answer(status="declined", answer="That is not in the sources.", tool_calls=[]))
    assert "The app declined because the sources do not hold this answer." in dec and "✓ Checked" not in dec


def test_a_number_the_app_did_not_produce_is_flagged_as_in_the_app(data, filt):
    page = B.build(data, filt, answer=answer(unsupported_numbers=["9.9%"]))
    assert ("Check this answer: these numbers were not produced by the app's calculations: 9.9%. "
            "Do not quote them without checking.") in page
    assert "✓ Checked" not in page
    assert "✓ Checked: every number in this answer was found" in B.build(data, filt, answer=answer())


def test_text_from_the_question_or_answer_is_never_read_as_html(data, filt):
    page = B.build(data, filt, answer=answer(question="<script>alert(1)</script>?", answer="<b>bold</b> [x 1]"))
    assert "<script>alert(1)" not in page and "&lt;script&gt;" in page and "&lt;b&gt;bold" in page


def test_a_later_start_than_the_period_is_shown(data):
    f = A.Filters(T("2017-01-01"), T("2026-08-01"), ["0", "01"], "Bahraini", "yoy")    # Bahraini figures start 2019
    figs = B.figures(data, f)
    assert "Period from" in figs.columns
    assert "Period from" not in B.figures(data, A.Filters(T("2024-09-01"), T("2026-08-01"), ["0", "01"],
                                                          "National", "yoy")).columns


def test_the_file_is_named_for_the_month_and_households(filt):
    assert B.file_name(filt) == "PriceLens_brief_2026-08_national.html"


# ---------------------------------------------------------------- in the app
def test_the_app_offers_the_brief_below_the_report_and_leaves_the_report_as_it_was():
    page = (SRC / "page.py").read_text(encoding="utf-8")
    assert page.index('"Download the summary report"') < page.index('"Download the one-page brief (for managers)"')
    assert 'key="dl_brief"' in page and "B.build(data, f, answer=last)" in page
    assert "page = R.build(data, f, by_nat, answer=last, colours=series_colours(codes)," in page
    assert "import brief" not in (SRC / "report.py").read_text(encoding="utf-8")   # the report does not depend on it


# ---------------------------------------------------------------- the measurement
def test_the_measurement_writes_one_row_per_case(data, tmp_path):
    out = tmp_path / "m.csv"
    rows = M.run(data, count_pages=False, out=out, answers=[("t Q1", answer())], quiet=True)
    assert len(rows) == 36 + 2                                   # 36 selections; the answer with 4 and 9 rows
    with out.open(encoding="utf-8") as fh:
        assert next(csv.reader(fh)) == M.FIELDS
    assert all(r["figures_identical"] == r["figures_compared"] for r in rows)
    text = M.summary(rows)
    assert "Cases: 38 (36 selections, 2 with a development answer)" in text and "A4 pages" not in text


def test_the_development_answers_come_from_the_workbook_and_never_the_held_out_ones():
    import openpyxl
    sheet = openpyxl.load_workbook(M.WORKBOOK, read_only=True, data_only=True)["Test Set"]
    held_out = {r[0] for r in sheet.iter_rows(min_row=2, values_only=True) if r[0] and r[4] == "Held-out"}
    answers = M.development_answers()
    assert len(held_out) == 15 and len(answers) == 32 and {q.split()[0] for q, _ in answers} == {"v1", "v2"}
    assert not held_out & {q.split()[1] for q, _ in answers}


def test_the_brief_prints_on_one_a4_page(data, filt, tmp_path):
    browser = M.find_browser()
    if not browser:
        pytest.skip("no Chrome or Edge on this computer")
    n = M.pages(B.build(data, filt, answer=answer()), browser, tmp_path, "brief")
    if n is None:
        pytest.skip("the browser did not print")
    assert n == 1
