"""Enhancement 1: the query log in a database (src/dashboard/query_store.py) and its analysis
(src/dashboard/usage.py).

Every test uses a temporary SQLite file, so nothing is written to logs/ and no account is needed.
The last test runs the same checks against PostgreSQL, but only when QUERY_DB_URL_TEST is set and
psycopg is installed (see docs/enhancement_query_store.md).
"""
from __future__ import annotations

import json
import os
import threading
import uuid

import pandas as pd
import pytest

from src.dashboard import query_log as Q
from src.dashboard import query_store as S
from src.dashboard import usage as U
from src.pipeline import config
from src.qa import settings as qa_settings
from src.qa.engine import Answer, ToolCall

SRC = config.REPO_ROOT / "src" / "dashboard"


def passage(pid, cite, lang="en"):
    return {"id": pid, "citation": cite, "language": lang, "text": "The supplier shall display prices.",
            "status": "in force"}


def answer(**kw) -> Answer:
    base = dict(
        question="How much did food prices rise, and what must shops display?",
        answer="Food prices rose **8.2%**.",
        status="answered",
        tool_calls=[
            ToolCall("get_change", {"category": "food", "month": "2026-08"},
                     {"status": "ok", "code": "01", "name": "Food and Non-Alcoholic Beverages",
                      "population": "National", "display": "+8.2%"}),
            ToolCall("search_documents", {"query": "display prices"}, {"status": "ok", "passages": [
                passage("D4-A7", "Law 35/2012 (EN), Article 7 (p. 5)"),
                passage("D7-A3", "MO 51/2007, Article 3 (p. 2)", lang="ar"),
                passage("D4-A7", "Law 35/2012 (EN), Article 7 (p. 5)")]}),      # the same passage twice
        ],
        tokens={"prompt": 3000, "output": 100, "thinking": 0, "total": 3100}, latency_s=3.25, model_calls=2,
        settings={"version": "v1", "model": qa_settings.MODEL, "temperature": 0.0, "prompt": "v1"},
        asked_at="2026-12-02T19:05:00+00:00")
    base.update(kw)
    return Answer(**base)


def rec(session="s1", turn=1, **kw) -> dict:
    return Q.record(answer(**kw), session=session, turn=turn)


@pytest.fixture
def db(tmp_path):
    path = str(tmp_path / "queries.db")
    yield path
    S.close_all()


# ---------------------------------------------------------------- storing
def test_an_answer_is_stored_with_its_session_tool_calls_and_citations(db):
    assert S.save(rec(), url=db, environment="local")
    t = S.load(db)
    assert len(t["sessions"]) == 1 and t["sessions"].loc[0, "environment"] == "local"
    q = t["questions"].iloc[0]
    assert q["question"].startswith("How much") and q["status"] == "answered" and q["turn"] == 1
    assert q["version"] == "v1" and q["model"] == qa_settings.MODEL and q["latency_s"] == 3.25
    assert (q["prompt_tokens"], q["output_tokens"], q["total_tokens"], q["model_calls"]) == (3000, 100, 3100, 2)
    assert bool(q["verified"]) and q["unsupported_numbers"] == 0
    calls = t["tool_calls"].sort_values("position")
    assert list(calls["tool"]) == ["get_change", "search_documents"]
    assert calls.iloc[0]["category_code"] == "01" and calls.iloc[0]["population"] == "National"
    cites = t["citations"].sort_values("position")
    assert list(cites["passage_id"]) == ["D4-A7", "D7-A3"]                  # each passage once, in order
    assert list(cites["document"]) == [4, 7] and list(cites["source"]) == ["Law 35/2012 (EN)", "MO 51/2007"]
    assert list(cites["language"]) == ["en", "ar"]


def test_the_full_log_record_is_kept_so_no_field_is_lost(db):
    S.save(rec(), url=db, environment="local")
    conn, _ = S._connection(db)
    stored = conn.execute("SELECT record FROM questions").fetchone()[0]
    assert '"retrieval"' in stored and '"citations"' in stored and '"asked_at"' in stored


def test_a_question_saved_twice_is_stored_once(db):
    assert S.save(rec(), url=db, environment="local")
    assert S.save(rec(), url=db, environment="local")                 # e.g. a rerun of the page
    assert S.counts(db) == {"sessions": 1, "questions": 1, "tool_calls": 2, "citations": 2}


def test_a_conversation_keeps_its_turns_in_order(db):
    S.save(rec(turn=1), url=db, environment="local")
    S.save(rec(turn=2, question="And for Bahraini households?"), url=db, environment="local")
    q = S.load(db)["questions"].sort_values("turn")
    assert list(q["turn"]) == [1, 2] and q.iloc[1]["question"] == "And for Bahraini households?"


def test_saving_never_breaks_the_app(db, tmp_path):
    assert not S.save({"question": "no session or turn"}, url=db)            # unusable record
    (tmp_path / "a_file.txt").write_text("not a folder")
    assert not S.save(rec(), url=str(tmp_path / "a_file.txt" / "x.db"))      # a path that cannot be a database
    assert not S.save(rec(), url="postgresql://user:pw@127.0.0.1:1/none?connect_timeout=1")  # unreachable


def test_an_answer_is_stored_whole_or_not_at_all(db, monkeypatch):
    real_rows = S.rows

    def broken(record, environment):                       # a citation that breaks a NOT NULL rule
        s, q, calls, cites = real_rows(record, environment)
        return s, q, calls, cites + [(len(cites) + 1, "D9-P1", 9, "iGA", None, "en")]

    monkeypatch.setattr(S, "rows", broken)
    assert not S.save(rec(), url=db, environment="local")
    monkeypatch.setattr(S, "rows", real_rows)
    assert S.counts(db) == {"sessions": 0, "questions": 0, "tool_calls": 0, "citations": 0}
    assert S.save(rec(), url=db, environment="local")       # and the database still works afterwards


def test_a_dropped_connection_is_reopened(db):
    assert S.save(rec(turn=1), url=db, environment="local")
    conn, _ = S._OPEN[db]
    conn.close()                                            # as when Neon scales to zero and drops it
    assert S.save(rec(turn=2), url=db, environment="local")
    assert S.counts(db)["questions"] == 2


def test_the_schema_has_a_column_for_every_value_saved():
    s, q, calls, cites = S.rows(rec(), "local")
    ddl = "\n".join(S.schema(S.SQLITE))
    assert all(f"    {col} " in ddl for col in q)
    for d in (S.SQLITE, S.POSTGRES):                        # both dialects create the same four tables
        assert [stmt.split()[5] for stmt in S.schema(d) if stmt.startswith("CREATE TABLE")] == list(S.TABLES)


def test_measurement_sessions_are_kept_out_and_only_they_can_be_deleted(db):
    S.save(rec(session="real"), url=db, environment="local")
    S.save(rec(session=S.MEASURE_PREFIX + "abc"), url=db, environment="local")
    assert len(S.load(db)["questions"]) == 1
    assert len(S.load(db, include_measurements=True)["questions"]) == 2
    with pytest.raises(ValueError):
        S.delete_sessions("real", url=db)
    assert S.delete_sessions(S.MEASURE_PREFIX, url=db) == 1
    assert len(S.load(db, include_measurements=True)["questions"]) == 1


def test_the_screen_never_shows_the_database_address():
    # Obviously fake addresses (example.invalid is reserved and never resolves); no real credential.
    fake = "postgresql://user:password@example.invalid/testdb"
    assert S.where(fake) == "PostgreSQL (server)"
    fake_neon = "postgresql://user:password@example-host.example.neon.tech/testdb?sslmode=require"
    shown = S.where(fake_neon)
    assert shown == "PostgreSQL (Neon)" and "password" not in shown and "example-host" not in shown
    assert S.where(None) == "SQLite (queries.db)"


def test_where_it_runs_is_recorded(monkeypatch):
    monkeypatch.setenv("PRICELENS_ENVIRONMENT", "online")
    assert S.environment_name() == "online"
    monkeypatch.delenv("PRICELENS_ENVIRONMENT")
    assert S.environment_name() in ("local", "online")


def test_the_answer_does_not_wait_for_the_database(db, monkeypatch):
    real_insert, release = S._insert, threading.Event()

    def slow_insert(*args):                                 # a database that takes as long as we like
        release.wait(5)
        return real_insert(*args)

    monkeypatch.setattr(S, "_insert", slow_insert)
    before = S.saves_made()
    future = S.save_later(rec(), url=db, environment="local")
    assert not future.done()                                # save_later returned while the write is pending
    assert S.saves_made() == before                         # counted only once it is stored
    release.set()
    assert future.result(timeout=5) is True
    assert S.counts(db)["questions"] == 1 and len(S.write_times()) >= 1
    assert S.saves_made() == before + 1                     # so the Usage tab reads the database again


def test_the_background_writer_reads_the_address_in_the_app_and_keeps_the_order(db, monkeypatch):
    monkeypatch.setattr(S, "database_url", lambda: db)      # read once, in the app's thread
    futures = [S.save_later(rec(turn=n)) for n in (1, 2, 3)]
    assert [f.result(timeout=5) for f in futures] == [True, True, True]
    t = S.load(db)
    assert list(t["questions"].sort_values("question_id")["turn"]) == [1, 2, 3]


def test_the_local_database_file_is_never_committed():
    ignored = (config.REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "logs/" in ignored and S.SQLITE_PATH.parent.name == "logs"


def test_the_app_stores_every_answer_and_a_new_conversation_gets_a_new_id():
    ask = (SRC / "ask.py").read_text(encoding="utf-8")
    assert "query_store.save_later(query_log.record(ans, session=session, turn=turn))" in ask
    assert "query_store.save(" not in ask                                          # never in the answer's path
    assert ask.index("query_log.write(ans") < ask.index("query_store.save_later(")  # JSONL first
    assert "st.session_state.pop(SESSION_KEY, None)" in ask


def test_the_analysis_is_kept_outside_the_app():
    # feedback of 6 December 2026: no Usage tab; the record is still stored, and analysed by the script
    page = (SRC / "page.py").read_text(encoding="utf-8")
    assert '"Usage"' not in page and "usage.render" not in page and "from src.dashboard import usage" not in page
    usage = (SRC / "usage.py").read_text(encoding="utf-8")
    assert "import streamlit" not in usage and "def render" not in usage
    script = (SRC.parents[1] / "scripts" / "analyse_query_log.py").read_text(encoding="utf-8")
    assert "from src.dashboard import usage as U" in script


# ---------------------------------------------------------------- analysis
@pytest.fixture
def stored(db):
    S.save(rec(session="a", turn=1), url=db, environment="online")
    S.save(rec(session="a", turn=2, question="And for Bahraini households?", latency_s=5.0,
               asked_at="2026-12-02T19:07:00+00:00"), url=db, environment="online")
    S.save(rec(session="b", turn=1, status="declined", answer="That is not in the data.", tool_calls=[],
               latency_s=1.0, settings={"version": "v2", "model": qa_settings.MODEL, "temperature": 0.0},
               tokens={"prompt": 2000, "output": 50, "total": 2050}, asked_at="2026-12-03T06:00:00+00:00"),
           url=db, environment="local")
    return S.load(db)


def test_the_summary_counts_questions_conversations_days_and_answers(stored):
    s = U.summary(stored)
    assert (s["questions"], s["conversations"], s["days"]) == (3, 2, 2)
    assert (s["online"], s["local"]) == (2, 1)
    assert s["follow_up_share"] == 33.3 and s["declined_share"] == 33.3 and s["answered_share"] == 66.7
    assert s["median_latency_s"] == 3.2 or s["median_latency_s"] == 3.3           # median of 1.0, 3.25, 5.0
    assert s["first"].strftime("%d %b %H:%M") == "02 Dec 22:05"                  # Bahrain time


def test_questions_per_day_use_bahrain_dates(stored):
    days = U.by_day(stored)
    assert list(days["questions"]) == [2, 1]
    assert [d.strftime("%Y-%m-%d") for d in days["day"]] == ["2026-12-02", "2026-12-03"]


def test_every_day_between_the_first_and_last_question_is_shown_once(stored):
    later = stored["questions"].iloc[[0]].assign(question_id="q9", asked_at="2026-12-06T08:00:00+00:00")
    t = dict(stored, questions=pd.concat([stored["questions"], later], ignore_index=True))
    days = U.by_day(t)
    assert [d.strftime("%d %b") for d in days["day"]] == ["02 Dec", "03 Dec", "04 Dec", "05 Dec", "06 Dec"]
    assert list(days["questions"]) == [2, 1, 0, 0, 1]                  # days without questions show 0


def test_each_version_is_measured_separately_with_the_evaluation_cost_formula(stored):
    v = U.by_version(stored).set_index("version")
    assert v.loc["v1", "questions"] == 2 and v.loc["v2", "questions"] == 1
    assert v.loc["v2", "declined %"] == 100.0 and v.loc["v1", "answered %"] == 100.0
    assert v.loc["v1", "cost per 1,000 questions (USD)"] == round(1000 * (3000 * 0.30 + 100 * 2.50) / 1e6, 2)


def test_topics_households_documents_tools_and_statuses(stored):
    assert U.topics(stored).iloc[0].tolist() == ["01 Food and Non-Alcoholic Beverages", 2]
    assert U.households(stored).iloc[0].tolist() == ["National", 2]
    docs = U.documents(stored).set_index("document")
    assert docs.loc["Law 35/2012 (EN)", "answers citing it"] == 2
    tools = U.tools(stored).set_index("tool")
    assert tools.loc["get_change", "calls"] == 2 and tools.loc["get_change", "succeeded %"] == 100.0
    assert dict(U.statuses(stored).values) == {"Answered": 2, "Declined": 1}


def test_online_and_local_use_are_measured_separately(stored):
    e = U.by_environment(stored).set_index("where")
    online, local = e.loc["Online (pricelens-bh.streamlit.app)"], e.loc["On a member's computer"]
    assert (online["questions"], online["conversations"], online["answered %"]) == (2, 1, 100.0)
    assert online["median response (s)"] == 4.1 and online["90th percentile (s)"] == 4.8   # 3.25 s and 5.0 s
    assert (local["questions"], local["conversations"], local["answered %"]) == (1, 1, 0.0)
    assert local["median response (s)"] == 1.0


def test_an_error_is_counted_but_never_timed(db):
    S.save(rec(session="a", latency_s=2.0), url=db, environment="online")
    S.save(rec(session="a", turn=2, status="error", answer="", tool_calls=[], latency_s=60.0), url=db,
           environment="online")
    e = U.by_environment(S.load(db)).set_index("where").loc["Online (pricelens-bh.streamlit.app)"]
    assert e["questions"] == 2 and e["answered %"] == 50.0
    assert e["median response (s)"] == 2.0 and e["90th percentile (s)"] == 2.0     # the 60 s error is left out


def test_the_analysis_page_compares_online_and_local_use(stored):
    from scripts import analyse_query_log as AQ
    text = AQ.report(stored, "SQLite (queries.db)")
    assert "## Online and on a member's computer" in text
    assert "| Online (pricelens-bh.streamlit.app) | 2 | 1 | 100 | 4.1 | 4.8 |" in text   # like the other tables
    assert "| On a member's computer | 1 | 1 | 0 | 1 | 1 |" in text


def test_the_analysis_works_on_an_empty_record(db):
    t = S.load(db)
    assert U.summary(t) == {"questions": 0, "conversations": 0}
    for fn in (U.by_day, U.by_version, U.by_environment, U.topics, U.households, U.documents, U.tools,
               U.statuses):
        assert fn(t).empty


# ---------------------------------------------------------------- PostgreSQL (optional)
@pytest.mark.skipif(not os.environ.get("QUERY_DB_URL_TEST"), reason="set QUERY_DB_URL_TEST to test PostgreSQL")
def test_the_same_checks_pass_on_postgresql():
    pytest.importorskip("psycopg")
    url = os.environ["QUERY_DB_URL_TEST"]
    session = S.MEASURE_PREFIX + "test-" + uuid.uuid4().hex[:8]
    try:
        assert S.save(rec(session=session, turn=1), url=url, environment="local")
        assert S.save(rec(session=session, turn=1), url=url, environment="local")      # stored once
        assert S.save(rec(session=session, turn=2), url=url, environment="local")
        t = S.load(url, include_measurements=True)
        mine = t["questions"][t["questions"]["session_id"] == session]
        assert len(mine) == 2
        ids = set(mine["question_id"])
        assert len(t["citations"][t["citations"]["question_id"].isin(ids)]) == 4
        assert isinstance(pd.to_datetime(mine["asked_at"], utc=True).iloc[0], pd.Timestamp)
    finally:
        S.delete_sessions(S.MEASURE_PREFIX + "test-", url=url)
        S.close_all()


# ---------------------------------------------------------------- the two scripts
def test_the_measurement_times_each_save_and_removes_its_test_answers(db, tmp_path, monkeypatch):
    from scripts import measure_query_store as M
    monkeypatch.setattr(M, "RESULTS", tmp_path / "query_store_measurements.csv")
    S.save(rec(session="real"), url=db, environment="local")
    row = M.measure(db, n=10)
    assert row["saves"] == 10 and row["failed"] == 0 and row["_deleted"] == 2 and row["database"] == "SQLite"
    assert 0 < row["median_ms"] <= row["max_ms"] and row["first_save_ms"] > 0
    assert row["save_runs"] == M.BACKGROUND and 0 <= row["answer_waits_median_ms"] < row["median_ms"]
    M.write_row(row)
    M.write_row(row)
    lines = (tmp_path / "query_store_measurements.csv").read_text(encoding="utf-8").splitlines()
    assert lines[0] == ",".join(M.FIELDS) and len(lines) == 3
    assert S.counts(db)["questions"] == 1                           # only the real answer is left


def test_earlier_measurements_keep_their_values_when_columns_are_added(tmp_path, monkeypatch):
    from scripts import measure_query_store as M
    out = tmp_path / "query_store_measurements.csv"
    monkeypatch.setattr(M, "RESULTS", out)
    out.write_text("measured_at,database,saves,first_save_ms,mean_ms,median_ms,p95_ms,max_ms,failed\n"
                   "2026-12-02 22:45,PostgreSQL,50,4661.4,1609.0,1608.2,1622.9,1646.4,0\n", encoding="utf-8")
    M.write_row({"measured_at": "2026-12-02 23:10", "database": "PostgreSQL", "saves": 50, "median_ms": 1600.0,
                 "failed": 0, "save_runs": M.BACKGROUND, "answer_waits_median_ms": 0.05})
    lines = out.read_text(encoding="utf-8").splitlines()
    assert lines[0] == ",".join(M.FIELDS) and len(lines) == 3
    assert lines[1] == ("2026-12-02 22:45,PostgreSQL,50,4661.4,1609.0,1608.2,1622.9,1646.4,0,"
                        "before the answer,1608.2")
    assert lines[2].endswith(",in the background,0.05")


def test_the_analysis_page_has_totals_only_never_question_text(stored):
    from scripts import analyse_query_log as AQ
    text = AQ.report(stored, "SQLite (queries.db)")
    assert "**3 questions** in **2 conversations** over **2 days**" in text
    assert "## By app version" in text and "| v1 | 2 |" in text and "Law 35/2012 (EN)" in text
    assert "Bahraini households?" not in text and "How much did food" not in text
    assert AQ.table(pd.DataFrame(columns=["a"])) == "_None yet._\n"


def test_the_analysis_can_leave_out_the_test_questions_asked_before_a_day(stored):
    from datetime import date
    from scripts import analyse_query_log as AQ
    later = AQ.since(stored, date(2026, 12, 3))           # the questions of 2 December were tests
    assert U.summary(later)["questions"] == 1 and set(later["sessions"]["session_id"]) == {"b"}
    assert later["tool_calls"].empty and later["citations"].empty   # only the earlier answers had them
    assert AQ.since(stored, None) is stored
    text = AQ.report(later, "SQLite (queries.db)", date(2026, 12, 3))
    assert "--since 2026-12-03" in text and "before 03 December 2026" in text and "**1 question** in **1 conversation** over **1 day**" in text


def test_the_copy_for_the_tutor_holds_every_row_and_opens_like_the_database(db, tmp_path):
    # feedback of 6 December 2026: give the tutor a copy of the database he can open on his own computer
    import sqlite3
    import zipfile
    from scripts import export_query_db as X
    assert S.save(rec("s1", 1), url=db) and S.save(rec("s1", 2), url=db) and S.save(rec("measure-x", 1), url=db)
    path = X.export(db, out_dir=tmp_path / "out")
    with zipfile.ZipFile(path) as z:
        assert set(z.namelist()) == {X.DB_NAME, "README.txt", *(f"{t}.csv" for t in S.TABLES)}
        readme = z.read("README.txt").decode("utf-8")
        z.extract(X.DB_NAME, tmp_path / "open")
    copy = str(tmp_path / "open" / X.DB_NAME)
    original, copied = S.load(db, include_measurements=True), S.load(copy, include_measurements=True)
    for t in S.TABLES:                                       # every row, measurement sessions included
        key = list(original[t].columns[:2])
        pd.testing.assert_frame_equal(original[t].sort_values(key).reset_index(drop=True),
                                      copied[t].sort_values(key).reset_index(drop=True), check_dtype=False)
    con = sqlite3.connect(copy)
    record = con.execute("SELECT record FROM questions WHERE turn = 2 AND session_id = 's1'").fetchone()[0]
    con.close()
    assert json.loads(record)["question"].startswith("How much did food prices rise")    # the full record too
    assert "Neon" in readme and "logs/queries.db" in readme and "not on GitHub" in readme
    import re
    assert set(re.findall(r"([a-z]+)://", readme)) == {"https"}            # web links only, never the address
    S.close_all()
