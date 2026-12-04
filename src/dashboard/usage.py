"""Usage: an analysis of the accumulated query log (enhancement 1).

Brief Section 10 asks for "persistent storage of the query log and session history in a database, with
an analysis of the accumulated record". The record is stored by src/dashboard/query_store.py; this module
analyses it. The same functions feed:

  * the Usage tab of the app (render), and
  * scripts/analyse_query_log.py, which writes docs/query_log_analysis.md for the report.

Only totals are shown, never the text of a question: on the shared online app the record holds other
visitors' questions (the same rule as the F10 conversation download). Times are Bahrain time.
"""
from __future__ import annotations

import statistics

import pandas as pd

from src.dashboard.report import BAHRAIN

# USD per million tokens, paid tier of Gemini 3.5 Flash-Lite (docs/evaluation_plan.md, section 3,
# "Prices used"); the same formula as scripts/compare_runs.py, so figures can be compared with the evaluation.
PRICE_INPUT_PER_M, PRICE_OUTPUT_PER_M = 0.30, 2.50
STATUS_LABELS = {"answered": "Answered", "declined": "Declined", "error": "Error"}


def _times(q: pd.DataFrame) -> pd.Series:
    return pd.to_datetime(q["asked_at"], utc=True).dt.tz_convert(BAHRAIN)


def _share(part: int, whole: int) -> float | None:
    return round(100 * part / whole, 1) if whole else None


def summary(t: dict) -> dict:
    """Headline figures of the whole record."""
    q, s = t["questions"], t["sessions"]
    n = len(q)
    out = {"questions": n, "conversations": int(q["session_id"].nunique()) if n else 0}
    if not n:
        return out
    when = _times(q)
    env = q.merge(s[["session_id", "environment"]], on="session_id", how="left")["environment"]
    status = q["status"].value_counts()
    latency = pd.to_numeric(q["latency_s"], errors="coerce")
    out.update({
        "days": int(when.dt.date.nunique()),
        "first": when.min(), "last": when.max(),
        "online": int((env == "online").sum()), "local": int((env == "local").sum()),
        "follow_up_share": _share(int((pd.to_numeric(q["turn"]) > 1).sum()), n),
        "questions_per_conversation": round(n / out["conversations"], 2),
        "answered_share": _share(int(status.get("answered", 0)), n),
        "declined_share": _share(int(status.get("declined", 0)), n),
        "error_share": _share(int(status.get("error", 0)), n),
        "median_latency_s": round(float(latency.median()), 1),
        "mean_latency_s": round(float(latency.mean()), 1),
        "busiest_hour": int(when.dt.hour.value_counts().idxmax()),
    })
    return out


def by_day(t: dict) -> pd.DataFrame:
    """Questions on each day (Bahrain time), from the first day to the last; a day without questions shows 0."""
    q = t["questions"]
    if q.empty:
        return pd.DataFrame(columns=["day", "questions"])
    counts = _times(q).dt.tz_localize(None).dt.normalize().value_counts()
    every_day = pd.date_range(counts.index.min(), counts.index.max(), freq="D")
    return counts.reindex(every_day, fill_value=0).rename_axis("day").reset_index(name="questions")


def by_version(t: dict) -> pd.DataFrame:
    """Per app version (v1, v2): how often it answered or declined, response time, tokens and cost."""
    q = t["questions"].copy()
    cols = ["version", "questions", "answered %", "declined %", "error %", "every number checked %",
            "median response (s)", "90th percentile (s)", "mean input tokens", "mean output tokens",
            "cost per 1,000 questions (USD)"]
    if q.empty:
        return pd.DataFrame(columns=cols)
    q["version"] = q["version"].fillna("unknown")
    for c in ("latency_s", "prompt_tokens", "output_tokens"):
        q[c] = pd.to_numeric(q[c], errors="coerce")
    rows = []
    for version, g in q.groupby("version", sort=True):
        n = len(g)
        ok = g[g["status"] != "error"]
        prompt, output = g["prompt_tokens"].mean(), g["output_tokens"].mean()
        cost = 1000 * (prompt * PRICE_INPUT_PER_M + output * PRICE_OUTPUT_PER_M) / 1e6
        rows.append([version, n, _share(int((g["status"] == "answered").sum()), n),
                     _share(int((g["status"] == "declined").sum()), n), _share(int((g["status"] == "error").sum()), n),
                     _share(int(ok["verified"].fillna(False).astype(bool).sum()), len(ok)),
                     round(float(g["latency_s"].median()), 1), round(float(g["latency_s"].quantile(0.9)), 1),
                     round(float(prompt)) if pd.notna(prompt) else None,
                     round(float(output)) if pd.notna(output) else None,
                     round(float(cost), 2) if pd.notna(cost) else None])
    return pd.DataFrame(rows, columns=cols)


def topics(t: dict, top: int = 10) -> pd.DataFrame:
    """The categories asked about most: questions whose tool calls looked the category up."""
    c = t["tool_calls"]
    c = c[c["category_name"].notna() & (c["category_name"].astype(str) != "")]
    if c.empty:
        return pd.DataFrame(columns=["category", "questions"])
    label = c["category_code"].fillna("").astype(str).str.cat(c["category_name"].astype(str), sep=" ").str.strip()
    per_q = pd.DataFrame({"question_id": c["question_id"], "category": label}).drop_duplicates()
    out = per_q["category"].value_counts().head(top).rename_axis("category").reset_index(name="questions")
    return out


def households(t: dict) -> pd.DataFrame:
    """Which households the questions were about (National, Bahraini, Non-Bahraini)."""
    c = t["tool_calls"]
    c = c[c["population"].notna()]
    if c.empty:
        return pd.DataFrame(columns=["households", "questions"])
    per_q = c[["question_id", "population"]].drop_duplicates()
    return per_q["population"].value_counts().rename_axis("households").reset_index(name="questions")


def documents(t: dict) -> pd.DataFrame:
    """Each document cited: in how many answers, and how many passages."""
    c = t["citations"]
    if c.empty:
        return pd.DataFrame(columns=["document", "answers citing it", "passages cited"])
    name = c["source"].fillna("Unknown document")
    g = pd.DataFrame({"document": name, "question_id": c["question_id"]})
    out = g.groupby("document").agg(**{"answers citing it": ("question_id", "nunique"),
                                        "passages cited": ("question_id", "size")})
    return out.sort_values(["answers citing it", "passages cited"], ascending=False).reset_index()


def tools(t: dict) -> pd.DataFrame:
    """Each tool: how often the model called it, and how often the call succeeded."""
    c = t["tool_calls"]
    if c.empty:
        return pd.DataFrame(columns=["tool", "calls", "succeeded %"])
    g = c.groupby("tool").agg(calls=("tool", "size"), ok=("status", lambda s: int((s == "ok").sum())))
    g["succeeded %"] = [round(100 * o / n, 1) for o, n in zip(g["ok"], g["calls"])]
    return g.drop(columns="ok").sort_values("calls", ascending=False).reset_index()


def statuses(t: dict) -> pd.DataFrame:
    q = t["questions"]
    if q.empty:
        return pd.DataFrame(columns=["status", "questions"])
    s = q["status"].map(lambda v: STATUS_LABELS.get(v, v)).value_counts()
    return s.rename_axis("status").reset_index(name="questions")


# --------------------------------------------------------------------------
# The Usage tab
# --------------------------------------------------------------------------
def _bar(df: pd.DataFrame, x: str, y: str, colour: str, x_title: str, y_title: str):
    """Horizontal bars, longest first (the most-asked categories)."""
    import altair as alt

    return alt.Chart(df).mark_bar(color=colour, cornerRadiusEnd=4, size=18).encode(
        y=alt.Y(f"{x}:N", sort="-x", title=None, axis=alt.Axis(labelLimit=260, ticks=False, domain=False)),
        x=alt.X(f"{y}:Q", title=y_title, axis=alt.Axis(tickMinStep=1, format="d")),
        tooltip=[alt.Tooltip(f"{x}:N", title=x_title), alt.Tooltip(f"{y}:Q", title=y_title)])


def _day_bars(df: pd.DataFrame, colour: str):
    """One bar per day, each day labelled once and the bars centred on their day. (A time axis would tick every
    few hours and repeat the same date, with the bars pushed to its two ends.)"""
    import altair as alt

    df = df.assign(label=df["day"].dt.strftime("%d %b"))
    width = max(6, min(36, 540 // max(len(df), 1)))     # thin bars, narrower as the days add up
    return alt.Chart(df).mark_bar(color=colour, cornerRadiusEnd=4, size=width).encode(
        x=alt.X("label:O", sort=None, title="Day",
                axis=alt.Axis(labelAngle=0, labelOverlap="greedy", ticks=False)),
        y=alt.Y("questions:Q", title="Questions", axis=alt.Axis(tickMinStep=1, format="d")),
        tooltip=[alt.Tooltip("day:T", title="Day", format="%A %d %B %Y"),
                 alt.Tooltip("questions:Q", title="Questions")])


def _load(url: str | None, saves_made: int = 0) -> dict:
    """saves_made is only part of the cache key: when this server stores an answer, the tab reads again."""
    from src.dashboard import query_store
    return query_store.load(url)


def render(chart, colour: str = "#2a78d6") -> None:
    """The Usage tab. chart(altair_chart, height) is the dashboard's shared chart style (page._chart)."""
    import streamlit as st

    from src.dashboard import query_log, query_store

    st.markdown("<p class='pl-section'>How the tool is used</p>"
                "<p class='pl-section-sub'>Every question asked in the app is stored in a database, so the record "
                "survives restarts and can be analysed. Only totals are shown here, never the questions "
                "themselves.</p>", unsafe_allow_html=True)
    url = query_store.database_url()
    try:
        # Every tab is drawn on each rerun of the page, so the record is read again only when this server
        # has stored a new answer, and otherwise once a minute (for answers stored by other servers).
        t = st.cache_data(ttl=60, show_spinner=False)(_load)(url, query_store.saves_made())
    except Exception as exc:
        st.warning(f"The usage database could not be reached ({exc.__class__.__name__}). The app still answers "
                   "questions and writes them to the log file; check QUERY_DB_URL in the app's secrets.")
        return
    s = summary(t)
    log_lines = len(query_log.read())
    st.caption(f"Stored in: {query_store.where(url)} · {s['questions']} questions in the database · "
               f"{log_lines} lines in this server's log file (logs/queries.jsonl), which is emptied when the "
               "online app restarts. Updated after each answer, and every minute.")
    done = query_store.write_times()
    if done:
        st.caption(f"Saves made by this server since it started: {query_store.saves_made()} · median write time "
                   f"{statistics.median(done):,.0f} ms. Saving runs in the background, so answers never wait "
                   "for it.")
    if not s["questions"]:
        st.info("No questions stored yet. Ask one in the **Ask a question** tab and it will appear here.")
        return

    cols = st.columns(5)
    cols[0].metric("Questions", f"{s['questions']:,}")
    cols[1].metric("Conversations", f"{s['conversations']:,}")
    cols[2].metric("Days with questions", s["days"])
    cols[3].metric("Median response", f"{s['median_latency_s']:.1f} s")
    cols[4].metric("Declined", f"{s['declined_share']:.0f}%")
    st.caption(f"From {s['first']:%d %b %Y %H:%M} to {s['last']:%d %b %Y %H:%M} (Bahrain time) · "
               f"{s['online']} asked online, {s['local']} on a member's computer · "
               f"{s['follow_up_share']:.0f}% were follow-up questions · busiest hour {s['busiest_hour']:02d}:00.")

    st.markdown("**Questions per day**")
    chart(_day_bars(by_day(t), colour), height=220)

    st.markdown("**By app version**")
    st.dataframe(by_version(t), hide_index=True)
    st.caption(f"Cost is what the questions would cost at the paid Gemini price (USD {PRICE_INPUT_PER_M:.2f} per "
               f"million input tokens, USD {PRICE_OUTPUT_PER_M:.2f} per million output tokens), the formula used "
               "in the evaluation. The app itself runs on the free tier.")

    left, right = st.columns(2, gap="medium")
    with left:
        st.markdown("**Most-asked categories**")
        top = topics(t)
        if top.empty:
            st.caption("No category looked up yet.")
        else:
            chart(_bar(top, "category", "questions", colour, "Category", "Questions"),
                  height=max(160, 30 * len(top)))
    with right:
        st.markdown("**Households asked about**")
        st.dataframe(households(t), hide_index=True)
        st.markdown("**Answers**")
        st.dataframe(statuses(t), hide_index=True)

    st.markdown("**Documents cited**")
    docs = documents(t)
    if docs.empty:
        st.caption("No answer has cited a document yet (document search runs on a member's computer).")
    else:
        st.dataframe(docs, hide_index=True)
    with st.expander("Tools the model called"):
        st.dataframe(tools(t), hide_index=True)
