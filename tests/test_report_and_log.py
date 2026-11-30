"""F9 (summary report) and F10 (query log, model and settings display).

No Gemini call and no Streamlit: answers are built by hand from src/qa/engine.py's Answer,
exactly as the app stores them.
"""
from __future__ import annotations

import json

import pandas as pd
import pytest

from src.dashboard import query_log as Q
from src.dashboard import report as R
from src.dashboard import settings_view as SV
from src.documents import settings as doc_settings
from src.pipeline import analytics as A
from src.pipeline import config
from src.pipeline.run import build
from src.qa import settings as qa_settings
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


def passage(pid, cite, lang="en", text="The supplier shall display prices.", status=""):
    return {"id": pid, "citation": cite, "language": lang, "text": text, "status": status}


def answer(**kw) -> Answer:
    base = dict(
        question="How much did food prices rise, and what must shops display?",
        answer="Food prices rose **8.2%**.\n- Prices must be shown in dinars [Law 35/2012 (EN), Art. 7]",
        status="answered",
        tool_calls=[
            ToolCall("get_change", {"category": "food"}, {"status": "ok", "name": "Food", "population": "National",
                                                          "period": "2026-08", "display": "+8.2%"}),
            ToolCall("search_documents", {"query": "display prices"}, {"status": "ok", "passages": [
                passage("d4-7", "Law 35/2012 (EN), Article 7", status="amended"),
                passage("d7-3", "MO 51/2007, Article 3", lang="ar", text="يجب على التاجر أن يعلن عن السعر <b>"),
                passage("d4-7", "Law 35/2012 (EN), Article 7")]}),          # same passage twice
        ],
        tokens={"prompt": 3000, "output": 100, "total": 3100}, latency_s=3.25,
        settings={"version": "v1", "model": qa_settings.MODEL, "temperature": 0.0})
    base.update(kw)
    return Answer(**base)


# ---------------------------------------------------------------- F10: query log
def test_every_answer_is_one_json_line_with_what_the_brief_asks(tmp_path):
    log = tmp_path / "logs" / "queries.jsonl"
    assert Q.write(answer(), session="abc", turn=1, path=log)
    assert Q.write(answer(question="And for Bahraini households?"), session="abc", turn=2, path=log)
    lines = log.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    rec = json.loads(lines[0])
    # brief F10: question, answer, citations, response time, token usage (+ settings to reproduce it)
    assert rec["question"].startswith("How much") and "8.2%" in rec["answer"]
    assert rec["citations"] == ["Law 35/2012 (EN), Article 7", "MO 51/2007, Article 3"]
    assert rec["latency_s"] == 3.25 and rec["tokens"]["total"] == 3100
    assert rec["settings"]["model"] == qa_settings.MODEL and rec["settings"]["version"] == "v1"
    assert (rec["session"], rec["turn"]) == ("abc", 1) and json.loads(lines[1])["turn"] == 2
    assert [r["turn"] for r in Q.read(log)] == [1, 2]
    assert len(pd.read_json(log, lines=True)) == 2                   # usable in evaluation as it is


def test_log_problems_never_break_the_app(tmp_path):
    folder = tmp_path / "taken"
    folder.mkdir()
    assert Q.write(answer(), path=folder) is False                   # a folder where the file should be
    (tmp_path / "q.jsonl").write_text('{"turn": 1}\nnot json\n{"turn": 2}\n', encoding="utf-8")
    assert [r["turn"] for r in Q.read(tmp_path / "q.jsonl")] == [1, 2]
    assert Q.read(tmp_path / "missing.jsonl") == []


def test_conversation_download_holds_only_this_conversation():
    out = Q.conversation_jsonl([answer(), answer(question="Second?")], session="s1").decode("utf-8")
    recs = [json.loads(x) for x in out.splitlines()]
    assert [r["turn"] for r in recs] == [1, 2] and {r["session"] for r in recs} == {"s1"}
    assert Q.conversation_jsonl([]) == b""


def test_citations_follow_the_documents_display_rule():
    no_docs = answer(tool_calls=[ToolCall("search_documents", {}, {"status": "not_available"})])
    assert Q.citations(no_docs) == [] and Q.citations(answer())[0] == "Law 35/2012 (EN), Article 7"
    assert Q.SEARCH_TOOL == __import__("src.documents.tool", fromlist=["SEARCH"]).SEARCH


def test_logs_folder_stays_off_github_and_the_app_writes_after_each_answer():
    ignored = (config.REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "logs/" in ignored
    ask = (SRC / "ask.py").read_text(encoding="utf-8")
    assert "query_log.write(ans" in ask and "with SV.using(version)" in ask


# ---------------------------------------------------------------- F10: model and settings display
def test_settings_panel_names_the_model_and_the_one_setting_v1_and_v2_change():
    v1 = {r["Setting"]: r["Value"] for r in SV.rows("v1", documents_loaded=True)}
    v2 = {r["Setting"]: r["Value"] for r in SV.rows("v2", documents_loaded=True)}
    assert qa_settings.MODEL in v1["Model"] and qa_settings.MODEL_LABEL in v1["Model"]
    assert v1["Temperature"] == str(qa_settings.TEMPERATURE) and v1["Passages per search"] == str(doc_settings.TOP_K)
    differ = [k for k in v1 if v1[k] != v2[k]]
    assert differ == ["Settings version", "Also search with your question  ·  v1 off, v2 on"]
    assert (v1[differ[1]], v2[differ[1]]) == ("off", "on")
    data_only = SV.rows("v1", documents_loaded=False)
    assert "Search model" not in {r["Setting"] for r in data_only}
    assert "use the data only" in data_only[-1]["What it does"]


def test_choosing_v2_affects_one_question_only():
    assert (doc_settings.SEARCH_QUESTION_TOO, qa_settings.VERSION) == (False, "v1")
    with SV.using("v2"):
        assert doc_settings.SEARCH_QUESTION_TOO is True and qa_settings.VERSION == "v2"
        assert doc_settings.as_dict()["retrieval_version"] == "v2"
    assert (doc_settings.SEARCH_QUESTION_TOO, qa_settings.VERSION, doc_settings.VERSION) == (False, "v1", "v1")
    with pytest.raises(RuntimeError), SV.using("v2"):
        raise RuntimeError("model failed")
    assert doc_settings.SEARCH_QUESTION_TOO is False                  # put back even after an error
    with pytest.raises(ValueError):
        with SV.using("v3"):
            pass


# ---------------------------------------------------------------- F9: summary report
def test_report_has_figures_a_chart_and_the_cited_passages(data, filt):
    page = R.build(data, filt, answer=answer(), colours={"0": "#3b4456", "01": "#2a78d6", "04": "#eb6834"})
    assert page.startswith("<!DOCTYPE html>") and page.count("<svg") == 2          # line chart + bar chart
    figs = R.summary_frame(data, filt)
    for _, r in figs.iterrows():                                                # every key figure, as shown
        assert f"{r['Price level']:.1f}" in page and f"{r['vs a year earlier (%)']:+.1f}%" in page
    assert page.count("Law 35/2012 (EN), Article 7</b>") == 1                   # each passage once
    assert "dir='rtl' lang='ar'" in page and "changed by Law No. 28 of 2026" in page
    assert "&lt;b&gt;" in page and "<b>8.2%</b>" in page                        # document text escaped; app bold kept
    assert "<td><b>+8.2%</b></td>" in page                                      # the figure the tool returned
    assert R.esc(config.ATTRIBUTION.split(",")[0]) in page and "Before you quote a figure" in page


def test_report_without_a_question_or_after_an_error(data, filt):
    empty = R.build(data, filt)
    assert "No question has been asked in this session yet" in empty and empty.count("<svg") == 2
    failed = R.build(data, filt, answer=answer(status="error", answer="The model is busy.", tool_calls=[]))
    assert "The model could not answer" in failed and "Document passages cited" not in failed


def test_report_follows_the_filters(data):
    bh = A.Filters(T("2010-01-01"), T("2026-08-01"), ["0", "01"], "Bahraini", "index")
    page = R.build(data, bh, by_nat=True)
    assert "Bahraini households: figures start in May 2019" in page
    assert "· Non-Bahraini" in page and "Price level (April 2019 = 100)" in page
    assert R.file_name(bh) == "PriceLens_report_2026-08_bahraini.html"


def test_dashboard_table_csv_and_report_share_one_set_of_figures():
    page = (SRC / "page.py").read_text(encoding="utf-8")
    assert "show = R.summary_frame(data, f)" in page and "report_step(data, f, by_nat)" in page
