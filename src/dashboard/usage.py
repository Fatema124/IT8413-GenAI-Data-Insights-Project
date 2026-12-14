"""Usage: an analysis of the accumulated query log (enhancement 1).

Brief Section 10 asks for "persistent storage of the query log and session history in a database, with
an analysis of the accumulated record". The record is stored by src/dashboard/query_store.py; this module
analyses it, for scripts/analyse_query_log.py, which writes docs/query_log_analysis.md for the report.
The app itself has no Usage tab (feedback of 6 December 2026): the analysis is kept outside it.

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


def by_environment(t: dict) -> pd.DataFrame:
    """Online (the deployed app) against a member's computer: how much each is used, and how
    long an answer takes in each. The same question costs the same tokens in both, so only use and speed differ."""
    q, s = t["questions"].copy(), t["sessions"]
    cols = ["where", "questions", "conversations", "answered %", "median response (s)", "90th percentile (s)"]
    if q.empty:
        return pd.DataFrame(columns=cols)
    q = q.merge(s[["session_id", "environment"]], on="session_id", how="left")
    q["latency_s"] = pd.to_numeric(q["latency_s"], errors="coerce")
    names = {"online": "Online (pricelens-bh.streamlit.app)", "local": "On a member's computer"}
    rows = []
    for env in ("online", "local"):
        g = q[q["environment"] == env]
        if g.empty:
            continue
        ok = g[g["status"] != "error"]["latency_s"]        # an error has no answer to wait for
        rows.append([names[env], len(g), int(g["session_id"].nunique()),
                     _share(int((g["status"] == "answered").sum()), len(g)),
                     round(float(ok.median()), 1) if not ok.empty else None,
                     round(float(ok.quantile(0.9)), 1) if not ok.empty else None])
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
