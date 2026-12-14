"""A copy of the query log database for the tutor (feedback of 6 December 2026: "database to local, and how
he could run it").

    python -m scripts.export_query_db              # copies the online database (QUERY_DB_URL, Neon)
    python -m scripts.export_query_db --sqlite     # copies the local logs/queries.db instead

It writes logs/query_log_copy.zip, holding:
  * pricelens_query_log.db  every row of the four tables (sessions, questions, tool_calls, citations),
                            in one SQLite file with the same tables and columns as the online database;
  * one CSV per table       the same rows, for Excel;
  * README.txt              what each table holds, and how to open the copy.

The copy is for Moodle, not GitHub: it holds the questions people typed into the app. logs/ is git-ignored.
Nothing is changed in the database that is copied; the script only reads it.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import sqlite3
import zipfile
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from src.dashboard import query_store as S
from src.pipeline import config

OUT_DIR = config.REPO_ROOT / "logs"
DB_NAME = "pricelens_query_log.db"
ZIP_NAME = "query_log_copy.zip"

README = """PriceLens BH - copy of the query log database (IT8413 Group G2)
================================================================

Copied on {when} from: {source}
Rows: {rows}

Where the database is
---------------------
The online app (https://pricelens-bh.streamlit.app) stores every question and answer in a PostgreSQL
database on Neon (free plan, AWS US East). Its address and password are kept in the app's Secrets on
Streamlit Community Cloud and in each member's .streamlit/secrets.toml, never on GitHub. When the app runs on
a computer without that address, it uses a SQLite file instead: logs/queries.db in the project folder.

This folder is a copy of the database, made with:  python -m scripts.export_query_db

How to open it
--------------
* {db}: open it with DB Browser for SQLite (free, https://sqlitebrowser.org), or in Python:
      import sqlite3, pandas as pd
      con = sqlite3.connect("{db}")
      pd.read_sql("SELECT asked_at, question, status, version, latency_s FROM questions", con)
* The CSV files hold the same rows, one file per table, and open in Excel.
* The group's analysis of the record, from the project folder:
      python -m scripts.analyse_query_log --file path/to/{db} --since 2026-12-05

The four tables
---------------
sessions    one conversation: session_id, when it started (UTC), environment (local or online)
questions   one question and its answer: the question, the answer, status (answered / declined / error),
            settings version (v1 or v2), model, temperature, response time (s), tokens, whether every number
            in the answer was found in a tool result (verified), and the full log record as JSON
tool_calls  each tool the model called for an answer, in order, with its arguments and the category it read
citations   each document passage an answer cited, in order, with its document and citation

Notes
-----
* Times are in UTC (Bahrain is UTC+3). Questions asked before 5 December 2026 are the group's own tests;
  real use began that day.
* Sessions whose id starts with "measure-" were written by the group's timing script
  (scripts/measure_query_store.py); the analysis leaves them out.
* People were asked not to type personal information, but this copy holds the questions as typed, so it is
  shared with the tutor only and is not on GitHub.
"""


def _cell(value):
    """A value the SQLite copy and the CSV can hold (PostgreSQL returns JSON, times and decimals as objects)."""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, Decimal):
        return float(value)
    return value


def read_all(url: str | None) -> dict[str, tuple[list[str], list[tuple]]]:
    """Every row of the four tables, measurement sessions included: {table: (columns, rows)}."""
    out = {}
    with S._LOCK:
        conn, _ = S._connection(url)
        cur = conn.cursor()
        for table in S.TABLES:
            key = {"sessions": "session_id", "questions": "question_id"}.get(table, "question_id, position")
            cur.execute(f"SELECT * FROM {table} ORDER BY {key}")
            columns = [c[0] for c in cur.description]
            out[table] = (columns, [tuple(_cell(v) for v in row) for row in cur.fetchall()])
        conn.commit()                              # end the read transaction (PostgreSQL)
    return out


def write_copy(tables: dict[str, tuple[list[str], list[tuple]]], db_path: Path) -> None:
    """The rows in a new SQLite file with the app's own schema, so the copy works like the original."""
    db_path.unlink(missing_ok=True)
    con = sqlite3.connect(db_path)
    try:
        con.execute("PRAGMA foreign_keys = ON")
        for statement in S.schema(S.SQLITE):
            con.execute(statement)
        for table in S.TABLES:                     # parents first, for the foreign keys
            columns, rows = tables[table]
            marks = ", ".join("?" for _ in columns)
            con.executemany(f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({marks})", rows)
        con.commit()
    finally:
        con.close()


def export(url: str | None, out_dir: Path = OUT_DIR) -> Path:
    """Write the zip described at the top; returns its path."""
    out_dir.mkdir(parents=True, exist_ok=True)
    tables = read_all(url)
    db_path = out_dir / DB_NAME
    write_copy(tables, db_path)
    rows = ", ".join(f"{table} {len(tables[table][1])}" for table in S.TABLES)
    readme = README.format(when=f"{datetime.now():%d %B %Y, %H:%M}", source=S.where(url), rows=rows, db=DB_NAME)
    zip_path = out_dir / ZIP_NAME
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(db_path, DB_NAME)
        for table in S.TABLES:
            columns, data = tables[table]
            buf = io.StringIO()
            writer = csv.writer(buf)
            writer.writerow(columns)
            writer.writerows(data)
            z.writestr(f"{table}.csv", buf.getvalue().encode("utf-8-sig"))     # opens cleanly in Excel
        z.writestr("README.txt", readme)
    return zip_path


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sqlite", action="store_true", help="copy the local logs/queries.db, not QUERY_DB_URL")
    args = ap.parse_args()
    url = str(S.SQLITE_PATH) if args.sqlite else S.database_url()
    path = export(url)
    S.close_all()
    print(f"Copied {S.where(url)} to {path.relative_to(config.REPO_ROOT)} (for Moodle, not GitHub).")


if __name__ == "__main__":
    main()
