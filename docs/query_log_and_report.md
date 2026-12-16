# Query log, settings display and summary report (F9, F10)

Fatema Alashiri · Group G2 · 29/11/2026

This note explains what the three features do, where the code is, and why they were built this way.
The design reasons can be reused in the project report (the brief asks for report exporting and other
supporting features to be "documented and justified").

## F10 · Query log

**What the brief asks.** "Record every question asked, alongside the answers, citations, response time, and
token usage, in a structured log file that can be used in evaluation."

**What the app does.** After each answer, `src/dashboard/ask.py` calls `query_log.write(...)`
(`src/dashboard/query_log.py`), which appends one line to `logs/queries.jsonl`. Each line is
`Answer.to_record()` from `src/qa/engine.py` plus three fields:

| Field | Meaning |
|---|---|
| `question`, `answer`, `status` | The question, the answer shown, and whether it was answered, declined or failed |
| `citations` | The citation of every document passage the answer drew on, in order, each once |
| `latency_s` | Response time in seconds |
| `tokens` | Prompt, answer, thinking and total tokens |
| `tool_calls` | Every tool call, its arguments and the figures it returned (so every number can be checked) |
| `retrieval` | Ranks and scores of each document search |
| `thoughts` | Gemini's own summary of its thinking, in order, each with the number of tool calls made before it (from 16 December 2026; shown in the app, never part of the answer) |
| `settings` | The exact model and settings that produced the answer (v1 or v2) |
| `asked_at` | Time asked (UTC) |
| `session`, `turn` | A random id per browser session and the question's place in it, so a conversation reads back in order |

**Why JSON Lines.** One complete record per line can be appended safely while the app runs, a damaged line
does not spoil the rest, and the file loads straight into pandas (`pd.read_json(path, lines=True)`) or a
spreadsheet for evaluation. It uses the same record as the evaluation runs (`Answer.to_record()`), so a
question asked in the app and the same question in an evaluation run can be compared field by field.

**Why the log never breaks the app.** If the file cannot be written (a read-only disk, for example),
`write` returns `False` and the answer is still shown. A lock stops two browser tabs from mixing lines.

**Privacy and terms.** The log quotes MOIC and iGA document text, which their terms do not let us
republish, so `logs/` is in `.gitignore`. On the shared online app the file would also hold other visitors'
questions, so the download button in the app (*Download this conversation's log*) gives only the current
conversation, never the whole file.

**Operational trade-off (online app).** Streamlit Community Cloud does not keep files when the app restarts
or sleeps, so the online log is temporary. The log used for evaluation is the one written on a group
member's computer. Keeping it in a database is one of the brief's listed enhancements.

## F10 · Model and settings display

**What the brief asks.** "Show the configuration setting varied between v1 and v2, and display the model's
name and settings used, so that every reported result can be reproduced."

**What the app does.** The *Ask a question* tab has a *Model and settings* panel
(`src/dashboard/settings_view.py`). Its title names the model and the settings version, and it lists
every setting from `src/qa/settings.py` and `src/documents/settings.py` (`as_dict()`). The last row is the one
setting v1 and v2 change: *also search with your question* (`SEARCH_QUESTION_TOO`), off in v1 and on in v2.

A visitor can choose v2 for their own questions. The settings are module variables shared by everyone on
the same server, so `settings_view.using(version)` holds a lock while one question is answered and then puts
the defaults back: one visitor choosing v2 never changes another visitor's answers. v1 stays the default
because it is the evaluated app. When the documents are not on the server (the online app), the panel says
that answers use the data only, because v1 and v2 differ only in document search.

## F9 · Summary report

**What the brief asks.** "A downloadable summary report for the current selection, containing computed
figures, at least one visualization, and cited document passages."

**What the app does.** *Download the summary report* is step 4 in the sidebar, so it is visible from every
tab. `src/dashboard/report.py` builds one HTML page with:

1. the selection (households, period, categories, measure);
2. the key figures for every selected category (the same function feeds the dashboard table, its CSV and
   the report, so all three always agree);
3. the findings in plain words;
4. two charts: change over time and the comparison between categories, in the dashboard's colours;
5. the last question, its answer, the figure each tool returned, and the document passages it cited,
   with their citations and status (for example "changed by Law No. 28 of 2026"), Arabic right to left;
6. data notes (flagged 2022 values, coverage), the model and settings stored with the answer, the limits
   of use, and the licence statement.

**Why HTML.** It opens in any browser with no internet and no extra software, keeps Arabic passages right to
left, and prints to PDF from the browser (File, Print, Save as PDF). The charts are drawn as SVG inside the
file, so it needs nothing else and prints sharply. A PDF library would add a package and needs extra work to
shape Arabic text correctly. Other formats are one of the brief's listed enhancements.

**Safe content.** All text from the model and the documents is escaped, so a passage or answer can never
run code in the report. Passages are quoted only so the answer can be checked, and the report says the
publishers' terms do not allow republishing them.

**One-page brief (enhancement 3).** Under the report, *Download the one-page brief (for managers)* gives the same
figures, findings and sources on one A4 page, built from the same functions, so the two always agree
([`enhancement_brief.md`](enhancement_brief.md)).

## Tests

`tests/test_report_and_log.py` (11 tests): the log line holds every field the brief names and loads with
pandas; problems writing it never break the app; the conversation download holds only that conversation;
`logs/` is git-ignored; the settings panel names the model and shows exactly one setting differing between
v1 and v2; choosing v2 affects one question only, even after an error; the report holds the key figures, two
charts and each cited passage once, escapes document text, handles no question and a failed answer, and
follows the filters.
