# Enhancement 1: the query log in a database, with an analysis of the record

Lead: Fatema Alashiri. Brief Section 10 lists this direction: "Persistent storage of the query log and
session history in a database, with an analysis of the accumulated record."

## Why it is needed

F10 writes every question to `logs/queries.jsonl` ([query_log_and_report.md](query_log_and_report.md)). On
Streamlit Community Cloud the app's own disk is wiped whenever the app restarts or goes to sleep, so every
question asked online is lost, and nobody can see how the tool is used: which questions people ask, how often it
declines, how fast it answers, which documents it relies on. A single file is also awkward to analyse across
conversations, days and app versions.

## What was built

**Storage** ([`src/dashboard/query_store.py`](../src/dashboard/query_store.py)). After each answer, the app writes
the JSONL line as before and then hands the same record to a background writer, which stores it in a database
while the answer is already on screen (see [Results](#results) for why):

- **Online**, and whenever `QUERY_DB_URL` is set: PostgreSQL on the Neon free plan. The database is not on the
  app's disk, so it survives restarts.
- **On a member's computer without `QUERY_DB_URL`**: SQLite, in `logs/queries.db` (git-ignored like the JSONL log).

The record is split into four tables, one row per thing, linked by keys:

```mermaid
erDiagram
    sessions ||--o{ questions : "has"
    questions ||--o{ tool_calls : "made"
    questions ||--o{ citations : "cited"
    sessions {
        text session_id PK
        timestamptz started_at
        text environment "local or online"
    }
    questions {
        bigint question_id PK
        text session_id FK
        int turn "unique with session_id"
        timestamptz asked_at
        text question
        text answer
        text status "answered, declined, error"
        text version "v1 or v2"
        text model
        real latency_s
        int prompt_tokens
        int output_tokens
        bool verified
        jsonb record "the full log record"
    }
    tool_calls {
        bigint question_id PK
        int position PK
        text tool
        text status
        text category_code
        text category_name
        text population
        jsonb arguments
    }
    citations {
        bigint question_id PK
        int position PK
        text passage_id
        int document
        text source
        text citation
        text language
    }
```

`questions` also keeps the full log record as JSON, so no field of the F10 record is lost even if it has no
column of its own (for example the retrieval ranks and scores).

**Safeguards**

| Risk | What the code does |
|---|---|
| The database is slow or far away | The save runs in the background (`save_later()`), so the answer is shown without waiting for it. One writer stores the answers one at a time, in the order they were asked. |
| The database is down or unreachable | `save()` never raises: it returns False, and the answer is shown as usual. The JSONL line is written first, so nothing is lost on a member's computer. Connecting times out after 5 seconds. |
| Half an answer stored | Each answer is one transaction: the question, its tool calls and its citations are stored together, or not at all. |
| The same answer stored twice | `(session_id, turn)` is unique, so a second save changes nothing. |
| Neon drops idle connections | The free plan scales to zero after 5 minutes. A dropped connection is reopened once, automatically. |
| The password shown on screen | The analysis names only the kind of database ("PostgreSQL (Neon)"), never its address, user name or password. The string lives only in `.streamlit/secrets.toml` and Streamlit Cloud's Secrets. |

**A small F10 fix.** "Start a new conversation" used to keep the same session id, so turn numbers restarted at 1
inside one session. Each new conversation now gets a new id, which keeps `(session_id, turn)` unique in both the
JSONL log and the database.

**Analysis** ([`src/dashboard/usage.py`](../src/dashboard/usage.py)). `python -m scripts.analyse_query_log` writes
`docs/query_log_analysis.md` for the report: questions per day, conversations, follow-up share, answered and
declined shares, response times and tokens by version, cost at the paid price, most-asked categories, households,
documents cited and tools used.

**No Usage tab in the app (12 December 2026).** The app had a Usage tab with the same figures until 12 December. The
tutor's feedback of 6 December was that the analysis does not need to be inside the app, which is for the
department's employees, so the tab was removed. The record is still stored exactly as before; only where its
analysis is shown changed. The measurements in section 3 were read from that tab while it existed.

The analysis shows totals only, never the text of a question, because on the shared online app the record holds other
visitors' questions (the same rule as the F10 conversation download).

## Privacy and governance

- Questions and answers asked online are now stored on Neon's servers (AWS US East), not only on the app's
  temporary disk. The Ask tab tells users that questions are stored for analysis and asks them not to type personal
  information.
- When documents are used (on a member's computer), the stored record includes the passages the answer drew on.
  The database is private to the group and nothing from it is published; the analysis page shows totals only.
- Only the group holds the connection string. The free plan gives 1 GB per project; a stored answer takes a few
  kilobytes.

## How the effect is measured

1. **Persistence (does the record survive a restart?).** On the online app, ask 10 questions that are not in the
   test set and note the Usage tab's two counts: questions in the database and lines in the server's log file (the
   tab was removed on 12 December; the database count now comes from `python -m scripts.analyse_query_log`).
   Reboot the app from Streamlit Cloud (⋮ → Reboot app) and read the two counts again. Without the database the 10
   questions are lost (0% kept); with it they remain (100% kept).
2. **Time added to each answer.** `python -m scripts.measure_query_store` stores 50 test answers in Neon the way
   the app does and times two things: the write itself (from the call to the committed transaction) and how long
   the answer waits for it. `--sqlite` does the same locally. Each run adds a row to
   [`results/query_store_measurements.csv`](../results/query_store_measurements.csv); the test answers are deleted
   afterwards. The online app's Usage tab also showed the median write time of the saves made on the server.
3. **The analysis of the accumulated record.** After the group has used the app for a few days,
   `python -m scripts.analyse_query_log` writes `docs/query_log_analysis.md`.

## Results

All measured on 2 December 2026.

### 1. Persistence across a restart

On the online app, 10 questions that are not in the test set were asked, the Usage tab was read, the app was
rebooted from Streamlit Cloud, and the tab was read again. The first run had no `QUERY_DB_URL` in the app's Secrets,
so the app fell back to SQLite on the server's own disk: the condition without the enhancement's database.

| Online app | Before the reboot | After the reboot | Questions kept |
|---|---|---|---|
| Without the database (SQLite on the server's disk) | 10 in the database, 10 lines in the log file | 0 and 0 | **0 of 10 (0%)** |
| With the database (PostgreSQL on Neon) | 10 saves stored by the server, 10 lines in the log file | 12 in the database (the 10, plus 2 asked earlier on a member's computer), 0 lines in the log file | **10 of 10 (100%)** |

The JSONL log of F10 was emptied by both reboots; only the database kept the record. (In the screenshot taken before
the second reboot the database count still showed 8, because the tab then read the database once a minute; the
server's own count of stored saves showed all 10. The tab now reads the database again after each stored answer.)

### 2. Time added to each answer

The first version saved the answer before showing it. Measured from a member's computer in Bahrain with
`scripts/measure_query_store.py` (50 saves per row; the median and 95th percentile leave out the first save, which
also opens the connection):

| Version | Database | Median write | 95th percentile | First save | The answer waits (median) | Failed |
|---|---|---|---|---|---|---|
| Save before the answer | PostgreSQL on Neon (AWS US East) | 1,608 ms | 1,623 ms | 4,661 ms | 1,608 ms | 0 of 50 |
| Save before the answer | SQLite on the same computer | 8 ms | 12 ms | 57 ms | 8 ms | 0 of 50 |
| Save in the background | PostgreSQL on Neon (AWS US East) | 1,552 ms | 1,559 ms | 7,719 ms | **0.07 ms** | 0 of 50 |
| Save in the background | SQLite on the same computer | 7 ms | 9 ms | 13 ms | **0.02 ms** | 0 of 50 |

A save to Neon took about 1.6 s from Bahrain, almost all of it network round trips to the United States, so in the
first version every answer appeared 1.6 s later: a third on top of v2's 4.8 s mean response time on the held-out
set. The save was therefore moved to a background writer (`save_later()`). The write takes as long as before, but
the answer now waits under a tenth of a millisecond for it, and an unreachable database (up to two 5-second
connection attempts) no longer delays it either. The first save is slower (4.7 s and 7.7 s) because it opens the
connection and may wake the database, which the free plan suspends after 5 idle minutes.

On the online app, which runs on Streamlit Community Cloud, the median write time of the 10 online saves was
**372 ms** (Usage tab), against 17 ms for SQLite on the server's own disk in the run without the database.

### 3. Analysis of the accumulated record

`python -m scripts.analyse_query_log --since 2026-12-05` turns the stored record into
[`query_log_analysis.md`](query_log_analysis.md) (generated 15/12/2026), with totals only and never the questions
themselves. The questions of 2-4 December were the group's own tests, including the restart test above, and are
left out. (A first snapshot on 3 December, of those 17 test questions, checked that the analysis works from end to
end.)

**The record, 5-12 December 2026.** 38 questions in 13 conversations, on 4 days: 19 on 5 December, 13 on
6 December, 3 on 11 December and 3 on 12 December. 35 were asked on the live app and 3 on a member's computer;
22 with v1 and 16 with v2, chosen under *Model and settings*.

| Measure | Result |
|---|---|
| Follow-up questions | 25 of 38 (65.8%); 2.9 questions per conversation |
| Answered, declined, error | 26 (68.4%), 12 (31.6%), 0 |
| Answers in which every number was found in a tool result | v1: 21 of 22 (95.5%); v2: 13 of 16 (81.2%) |
| Response time, median | 4.2 s overall; 4.8 s online, 1.9 s on a member's computer (3 questions) |
| Cost per 1,000 questions, at the paid price | v1 $2.60, v2 $2.92 |
| Category asked about most | the overall index (9 questions); no other category more than 2 |
| Households asked about | national 15, non-Bahraini 2, Bahraini 0 |
| Answers citing a document | none |
| Tool calls | 48; all succeeded except 1 of the 5 `calculate` calls |

**What the record shows.**

1. **Follow-up questions are the usual way to ask.** Two in three questions built on the one before, so the
   conversation memory (F8, the last 3 turns) is used in most conversations, not only in the test set's one
   follow-up pair (Q13).
2. **The overall index is what people ask about first.** It was looked up for 9 questions, and no other category
   for more than 2. The dashboard's default selection, which starts with the overall index, fits this.
3. **The number check works in real use.** It flagged 4 answers (1 from v1, 3 from v2), and each was shown with
   the app's warning not to quote those numbers without checking. Without the check, these numbers would have
   reached the user unmarked.
4. **Real questions cost less than the test set's.** At the same prices, $2.60 (v1) and $2.92 (v2) per 1,000
   questions, against $4.55 and $4.33 on the held-out questions, so everyday questions used fewer tokens. The
   evaluation's cost estimate is therefore on the safe side.
5. **No answer cited a document.** 35 of the 38 questions were asked on the live app, which does not hold the
   documents because their publishers' terms do not allow republishing them. Questions about sellers' obligations
   can only be answered on a member's computer, as the README and the Ask tab state.
6. **One question in three was declined.** The analysis shows totals only, so it does not say which ones; the copy
   for the tutor (below) holds the questions themselves.

**Limits.** The record is small: 38 questions from the group and visitors to the live app in the review period,
not a department's daily use. Topics are counted from the tool calls, because the analysis never shows the
questions. A department would run the same script each month over weeks of use.

**Effect.** 35 of the 38 questions were asked on the live app, whose own log file is emptied whenever the app
restarts or goes to sleep (section 1 above). Only the database kept them, so without the enhancement this analysis
of real use could not have been made.

## Setting it up

1. Create a free project on [Neon](https://neon.com) and copy its connection string (it starts with
   `postgresql://` and ends with `?sslmode=require`).
2. Add it to `.streamlit/secrets.toml` as `QUERY_DB_URL = "..."` and to the app's Secrets on Streamlit Community
   Cloud.
3. `pip install -r requirements.txt` (adds `psycopg`, the PostgreSQL driver).

Without `QUERY_DB_URL` the app uses `logs/queries.db`, so the enhancement also works with no account at all.

To run the database tests against PostgreSQL too, set `QUERY_DB_URL_TEST` to a connection string before
`python -m pytest`; the test writes only "measure-test-..." sessions and deletes them.

## A copy for the tutor (12 December 2026)

The tutor asked where the database is and how he could look at it on his own computer (feedback of
6 December 2026). The online database is on Neon (PostgreSQL, free plan, AWS US East); its address stays in
the Secrets, so it is not shared. Instead, `python -m scripts.export_query_db` copies every row of the four
tables into `logs/query_log_copy.zip`:

| In the zip | What it is |
|---|---|
| `pricelens_query_log.db` | One SQLite file with the same tables and columns as the online database |
| `sessions.csv`, `questions.csv`, `tool_calls.csv`, `citations.csv` | The same rows, for Excel |
| `README.txt` | Where the database is, what each table holds, and how to open the copy |

The script only reads the database. The zip goes to Moodle, not GitHub, because it holds the questions people
typed (`logs/` is git-ignored). The copy works with the group's analysis:
`python -m scripts.analyse_query_log --file pricelens_query_log.db --since 2026-12-05`.

## Files

| File | What it does |
|---|---|
| [`src/dashboard/query_store.py`](../src/dashboard/query_store.py) | The tables, saving and loading |
| [`src/dashboard/usage.py`](../src/dashboard/usage.py) | The analysis (used by `scripts/analyse_query_log.py`) |
| [`src/dashboard/ask.py`](../src/dashboard/ask.py) | Saves each answer to the database, in the background, after the JSONL line |
| [`scripts/measure_query_store.py`](../scripts/measure_query_store.py) | Measures the write time and how long the answer waits |
| [`scripts/analyse_query_log.py`](../scripts/analyse_query_log.py) | Writes the analysis page for the report |
| [`scripts/export_query_db.py`](../scripts/export_query_db.py) | Writes the copy of the database for the tutor |
| [`tests/test_query_store.py`](../tests/test_query_store.py) | 28 tests: storing, saving in the background, safeguards, analysis, the copy and the scripts |
