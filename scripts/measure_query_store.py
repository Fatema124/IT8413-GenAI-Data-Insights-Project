"""Measure enhancement 1 (the query log in a database): how long a save takes, how long the answer
waits for it, and what is stored.

    python -m scripts.measure_query_store                   # write time, on the database in secrets.toml
    python -m scripts.measure_query_store --sqlite          # the same on the local SQLite file
    python -m scripts.measure_query_store --counts          # what is stored now (before/after a restart)

Write time: the script stores --n test answers (default 50), each shaped like a real answer with two
tool calls and two citations, the way the app does (query_store.save_later, in the background), and
times each save from the call to the committed transaction. The first save is reported apart, because
it also opens the connection and, on Neon, may wake the database after 5 idle minutes.

Answer wait: how long save_later() takes to return, which is how long the app holds back the answer.
Rows measured before the save moved to the background have save_runs = "before the answer": then the
answer waited for the whole save. The test answers go in sessions named "measure-...", which the Usage tab and
the analysis leave out, and the script deletes them at the end.

Each run adds one row to results/query_store_measurements.csv (no question text, no password).
"""
from __future__ import annotations

import argparse
import csv
import statistics
import time
import uuid
from datetime import datetime

from src.dashboard import query_log, query_store
from src.dashboard.report import BAHRAIN
from src.pipeline import config

RESULTS = config.REPO_ROOT / "results" / "query_store_measurements.csv"
FIELDS = ["measured_at", "database", "saves", "first_save_ms", "mean_ms", "median_ms", "p95_ms", "max_ms",
          "failed", "save_runs", "answer_waits_median_ms"]
BACKGROUND = "in the background"              # query_store.save_later (from enhancement 1's second version)
BEFORE = "before the answer"                   # the first version: the answer was shown after the save


def sample_record(session: str, turn: int) -> dict:
    """A record shaped like a real answer: two tool calls, two citations, settings, tokens."""
    return {
        "question": "How much did food prices rise in the year to August 2026, and what must shops display?",
        "answer": "Food and Non-Alcoholic Beverages rose 8.2% in the year to August 2026. Shops must display "
                  "prices in Bahraini dinars [Law 35/2012 (EN), Article 7 (p. 5)].",
        "status": "answered",
        "tool_calls": [
            {"name": "get_change", "arguments": {"category": "food", "month": "2026-08", "measure": "yoy"},
             "result": {"status": "ok", "code": "01", "name": "Food and Non-Alcoholic Beverages",
                        "population": "National", "display": "+8.2%"}},
            {"name": "search_documents", "arguments": {"query": "display prices"},
             "result": {"status": "ok", "passages": [
                 {"id": "D4-A7", "citation": "Law 35/2012 (EN), Article 7 (p. 5)", "language": "en", "text": "..."},
                 {"id": "D7-A3", "citation": "MO 51/2007, Article 3 (p. 2)", "language": "ar", "text": "..."}]}}],
        "unsupported_numbers": [], "tokens": {"prompt": 7200, "output": 90, "thinking": 0, "total": 7290},
        "latency_s": 2.5, "model_calls": 2, "retries": 0, "error": None, "retrieval": [],
        "settings": {"version": "v2", "model": "gemini-3.5-flash-lite", "temperature": 0.0, "prompt": "v1"},
        "asked_at": datetime.now(BAHRAIN).isoformat(timespec="seconds"), "verified": True,
        "citations": ["Law 35/2012 (EN), Article 7 (p. 5)", "MO 51/2007, Article 3 (p. 2)"],
        "session": session, "turn": turn,
    }


def measure(url: str | None, n: int) -> dict:
    run = f"{query_store.MEASURE_PREFIX}{uuid.uuid4().hex[:8]}"
    query_store.close_all()                    # the first save opens the connection, as in a fresh app
    times, waits, failed = [], [], 0
    for i in range(n):
        rec = sample_record(f"{run}-{i // 5}", i % 5 + 1)        # conversations of 5 questions
        start = time.perf_counter()
        future = query_store.save_later(rec, url=url, environment="local")
        waits.append(1000 * (time.perf_counter() - start))      # what the answer waits for
        ok = future.result()                                    # the script waits, to time the write itself
        times.append(1000 * (time.perf_counter() - start))
        failed += not ok
    deleted = query_store.delete_sessions(run, url=url)
    query_store.close_all()
    later = times[1:] or times
    return {
        "measured_at": datetime.now(BAHRAIN).strftime("%Y-%m-%d %H:%M"),
        "database": query_store.where(url).split(" (")[0], "saves": n,
        "first_save_ms": round(times[0], 1), "mean_ms": round(statistics.mean(later), 1),
        "median_ms": round(statistics.median(later), 1),
        "p95_ms": round(sorted(later)[max(0, int(0.95 * len(later)) - 1)], 1),
        "max_ms": round(max(later), 1), "failed": failed, "save_runs": BACKGROUND,
        "answer_waits_median_ms": round(statistics.median(waits), 2), "_deleted": deleted,
    }


def write_row(row: dict) -> None:
    """Add one row. Rows from before the last two columns existed keep their values and get them filled
    in: the save then ran before the answer was shown, so the answer waited for the whole save."""
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    if RESULTS.exists():
        with RESULTS.open(newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
    for old in rows:
        if not old.get("save_runs"):
            old["save_runs"], old["answer_waits_median_ms"] = BEFORE, old.get("median_ms", "")
    with RESULTS.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows + [row])


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sqlite", action="store_true", help="use the local SQLite file, not QUERY_DB_URL")
    ap.add_argument("--n", type=int, default=50, help="number of test answers to store (default 50)")
    ap.add_argument("--counts", action="store_true", help="only show what is stored now")
    args = ap.parse_args(argv)
    url = str(query_store.SQLITE_PATH) if args.sqlite else query_store.database_url()

    if args.counts:
        t = query_store.load(url)
        env = t["sessions"]["environment"].value_counts().to_dict()
        print(f"Database: {query_store.where(url)}")
        for name in query_store.TABLES:
            print(f"  {name:<11} {len(t[name]):>6}")
        print(f"  sessions by environment: {env}")
        print(f"Log file on this computer (logs/queries.jsonl): {len(query_log.read())} lines")
        return

    if args.n < 2:
        ap.error("--n must be at least 2")
    print(f"Storing {args.n} test answers in {query_store.where(url)} ...")
    row = measure(url, args.n)
    write_row(row)
    print(f"  first save (opens the connection): {row['first_save_ms']} ms")
    print(f"  later saves: mean {row['mean_ms']} ms, median {row['median_ms']} ms, 95th percentile "
          f"{row['p95_ms']} ms, slowest {row['max_ms']} ms")
    print(f"  the answer waits: median {row['answer_waits_median_ms']} ms (the save runs in the background)")
    print(f"  failed: {row['failed']} · test answers removed afterwards: {row['_deleted']} sessions")
    print(f"Added to {RESULTS.relative_to(config.REPO_ROOT)}")


if __name__ == "__main__":
    main()
