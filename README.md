<div align="center">

<a href="https://pricelens-bh.streamlit.app">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.svg">
    <img src="docs/images/banner.svg" alt="PriceLens BH, Bahrain cost-of-living monitor: headline CPI for all households, January 2010 (derived) to August 2026, latest 104.2" width="100%">
  </picture>
</a>

<br><br>

[![Open the live app](https://img.shields.io/badge/Open%20the%20live%20app-pricelens--bh.streamlit.app-13264a?style=for-the-badge&logo=streamlit&logoColor=white)](https://pricelens-bh.streamlit.app)

[![Python](https://img.shields.io/badge/Python-3.12-1f5fae?style=flat-square&logo=python&logoColor=white)](https://www.python.org/downloads/)
[![Streamlit](https://img.shields.io/badge/Streamlit-dashboard-1f5fae?style=flat-square&logo=streamlit&logoColor=white)](https://streamlit.io)
[![Tests](https://img.shields.io/badge/tests-388%20passing-0f7a5c?style=flat-square)](tests/test_pipeline.py)
[![Development checks](https://img.shields.io/badge/development%20checks-33%2F33-0f7a5c?style=flat-square)](scripts/check_dev_answers.py)
[![Data](https://img.shields.io/badge/data-iGA%2C%20Kingdom%20of%20Bahrain-c9a227?style=flat-square)](https://www.data.gov.bh)

**IT8413 Generative AI for Data Insights · Group G2 · Bahrain Polytechnic** 🇧🇭

[**Live app**](https://pricelens-bh.streamlit.app) ·
[**Status**](#-project-status) ·
[**Quick start**](#-quick-start) ·
[**How it works**](#-how-it-works) ·
[**Data**](#-data) ·
[**Team**](#-team)

</div>

<br>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/stats-dark.svg">
  <img src="docs/images/stats.svg" alt="At a glance: 10,376 monthly records prepared; 3 official iGA datasets; 68 spending categories plus the overall index; prices from 2010 to 2026; 100% match with iGA's own table (5,574 values); 388 automated tests" width="100%">
</picture>

<br><br>

<div align="center">
  <a href="https://pricelens-bh.streamlit.app">
    <img src="docs/images/dashboard-framed.png" alt="PriceLens BH dashboard: white filter panel in four steps, navy header with a chart of overall prices, key-number cards with bar, column and line charts" width="96%">
  </a>
  <br>
  <sub>The live dashboard on Streamlit Community Cloud. Click the picture to open it.</sub>
</div>

<br>

## ✨ What it does

PriceLens BH turns Bahrain's official consumer price index into answers analysts can quote with confidence.
The data pipeline and analytics dashboard (F1 – F3) are live. Questions over the data and the documents (F4 – F8) are answered by Gemini, with every number computed by the app and every document statement cited to its article or page.
Every question is recorded with the settings that produced its answer (F10) in a database that survives restarts, a summary report can be downloaded (F9) with a one-page brief for managers, and a weekly check reports when iGA publishes new or revised data.

<table>
  <tr>
    <td width="33%" valign="top">
      <h3>🔎 Filters in 4 steps</h3>
      Quick periods or any range (Jan 2010 – Aug 2026), households, categories by hand or automatically (fastest
      rising, fastest falling, largest share of spending) and the measure.
    </td>
    <td width="33%" valign="top">
      <h3>📈 Five analytical views</h3>
      Change over time, comparison between categories, the spending basket with what drove prices, a month-by-month
      heat map, and annual averages year by year.
    </td>
    <td width="33%" valign="top">
      <h3>🧮 Numbers in plain words</h3>
      Every key number has a one-line explanation and a small bar, column or line chart with its values written on it; an "In plain words" summary is generated
      from the data.
    </td>
  </tr>
  <tr>
    <td width="33%" valign="top">
      <h3>🎯 Monitoring priorities</h3>
      Every division scored against the four criteria in our proposal: rising fastest, furthest from base, large share of spending, different by nationality.
    </td>
    <td width="33%" valign="top">
      <h3>🛡️ Data you can trust</h3>
      Every figure traces back to the dataset it came from. Known problems in the source are flagged on screen,
      empty views say why, and a "Before you quote a figure" box sets out the limits of use.
    </td>
    <td width="33%" valign="top">
      <h3>🏛️ Official look, runs anywhere</h3>
      A calm design with readable contrast, where colour is never the only signal. Open it online, or start it
      locally with one double-click on Windows or one command on macOS and Linux.
    </td>
  </tr>
</table>

## 🧩 Project status

| Part | Features | Status |
|---|---|---|
| Data pipeline and analytics dashboard | F1 · F2 · F3 | ✅ Done |
| Question answering over data, combined questions and follow-ups | F4 · F6 · F8 | ✅ Done ([`src/qa/`](src/qa/)) |
| Document retrieval, citations and refusal | F5 · F7 | ✅ Done ([`src/documents/`](src/documents/)) |
| Query log, configuration display and report export | F9 · F10 | ✅ Done ([how they work](docs/query_log_and_report.md)) |
| Evaluation runs (control, baseline, v1, v2) | – | ✅ Done; the 8 development questions reworded after the feedback of 06/12/2026 were re-run and scored on 11/12/2026, and v2 was run on the everyday-wording check (10 of 10 correct) ([evaluation plan and results](docs/evaluation_plan.md)) |
| Responsible AI assessment | – | ✅ Done ([harm, bias, governance and limits of use](docs/responsible_ai.md)) |
| Vendor benchmark (NotebookLM) | – | ✅ Done ([results and our choice](docs/benchmark.md)) |
| Enhancement 1: query log in a database, with an analysis of the record | – | ✅ Done: 10 of 10 questions kept across a restart (0 of 10 without the database); answers wait 0.07 ms for the save instead of 1.6 s; the analysis of real use covers 38 questions in 13 conversations, 5 – 12 December ([how it works and results](docs/enhancement_query_store.md)) |
| Enhancement 2: automated refresh of the sources | – | ✅ Done: every planted change found with no false alarms; the live check found October 2026 and a new Arabic column ([how it works and results](docs/enhancement_refresh.md)) |
| Enhancement 3: one-page brief for managers | – | ✅ Done: keeps every figure, finding and citation of the summary report (1,794 of 1,794 figures identical) on one A4 page in 98 of 100 cases, against a median of 3 pages for the report ([how it works and results](docs/enhancement_brief.md)) |
| Presentation and live demo | – | ⏳ Week 14 |
| Project report | – | ⏳ Due 31 December 2026 |

## ✅ Verified against the source

| Check | Result |
|---|---|
| Development questions that use the data | **33 / 33** checks pass (12 questions; for 3 of them the checks confirm the data cannot answer, so the tool must decline) |
| Dataset 1 vs iGA's own Table 2.01 | **5,574 / 5,574** values match |
| Our year-on-year and month-on-month % vs iGA's published % (Tables 2.02 and 2.03) | **4,744 / 4,746** and **4,777 / 4,779** (the 4 exceptions are errors in iGA's tables: iGA's own index numbers in Table 2.01 give our figure) |
| Dataset 2 vs iGA's Table 3 | **179** inconsistent values found in 2022, kept as published and flagged in the dashboard |
| 2010 headline, derived from iGA's 12-month changes | December 2010 computed two ways agrees to **0.000** points |
| Dataset 3 version | SHA-256 fingerprint matches the group's copy on every build |
| Automated tests | **388** (all pass; 8 need the prepared documents, 1 a test PostgreSQL database, 1 Chrome or Edge to print the brief and 1 Dataset 3, and are skipped without them) |

The 15 held-out test questions were run once, in the final evaluation, after v2 was frozen.

## 🚀 Quick start

> [!TIP]
> **Online:** just open the [live app](https://pricelens-bh.streamlit.app). To ask questions with your own free Gemini key,
> paste it into the **Gemini API key** box at the top of the Ask tab. The live app answers questions over the data. Questions
> over the documents (F5, F6) need the seven documents, which their publishers do not allow us to republish, so
> they run on a member's computer (step 1b) and in the live demonstration. The steps below are for running it on
> your own computer.

**You need:** Python 3.12 ([python.org](https://www.python.org/downloads/); on Windows tick **"Add python.exe to PATH"**).
Python 3.12 is what the document search and the evaluation script were run with. The document search needs a Python
older than 3.14 (its embedding library does not install on 3.14); with only 3.14 the app runs, but questions about the
documents cannot be answered.

#### 0 · Get the code

```bash
git clone https://github.com/Fatema124/IT8413-GenAI-Data-Insights-Project.git
cd IT8413-GenAI-Data-Insights-Project
```

Or, on GitHub, **Code → Download ZIP** and extract it.

#### 1 · Add Dataset 3 (from the Moodle submission)

**Quickest:** the group's Moodle submission includes `files_for_moodle.zip` (deliverable 6.2) with Datasets 1-3,
the seven documents, the transcriptions, the prepared search passages and the sources file. Extract it **into the
project folder** (its `data` and `docs` folders merge with the project's) and go to step 2: no poppler or Tesseract needed. The group makes the zip with
`python -m scripts.package_for_moodle`, which checks every file's fingerprint first. The steps below do the same
by hand.

iGA's Terms of Use don't allow this file to be republished, so it is **not in the repository**. Save it as:

```
data/raw/CPI-Tables-_Jan2020-Oct_2023.xlsx
```

Or run `python -m scripts.download_sources` to fetch it from iGA's website (its fingerprint is checked).

#### 1b · Add the documents (from the Moodle submission)

The seven documents (Docs 4 – 10) may not be republished either. Put the PDFs in `data/documents/raw/` and
Abrar's hand transcriptions (Docs 5, 7, 8) in `data/documents/transcribed/`, with the file names listed in
[`docs/document_preparation.md`](docs/document_preparation.md).

The `prepare` step needs **poppler** (`pdftotext`, `pdftoppm`; the group used 24.02) and **Tesseract 5** with the
English and Arabic languages (the group used 5.3.4), both on your `PATH`. On Windows, Git for Windows ships a
different `pdftotext` (Xpdf 4.00): it splits Docs 9 – 10 into different paragraphs, and
`tests/test_retrieval.py::test_passages_are_not_too_long` then fails. Check with `pdftotext -v`: Git's copy
prints "Copyright 1996-2017 Glyph & Cog, LLC". Without Tesseract and `pdftoppm`, Docs 4 and 6 cannot be read,
and `prepare` removes their old text. The app itself needs neither tool. Then build the text and the search passages once:

```bash
python -m src.documents.prepare      # checks each file's fingerprint and extracts the text
python -m src.documents.passages     # splits it into passages and builds the search index
```

The `data/documents/` folder is git-ignored, so none of this is ever committed.

#### 2 · Add the Gemini API key

Needed by the question-answering features (F4 – F8); the dashboard runs without it. Get a free key at
[Google AI Studio](https://aistudio.google.com/apikey), then either:

- **paste it into the app**: the **Gemini API key** box at the top of the Ask tab. It is used only for your
  questions in that browser session, and is never saved, logged or stored; or
- **save it for every session**: create `.streamlit/secrets.toml` (git-ignored, never committed) with your key in
  place of `your-key-here`:

  ```toml
  GEMINI_API_KEY = "your-key-here"
  ```

A key pasted into the box is used before the saved one. On Streamlit Community Cloud, the same line under
**App settings → Secrets** gives the live app a key of its own; without it, every visitor pastes their own.

**No credential is in the repository or its history.** Keys and the database address are read only from `.streamlit/secrets.toml`, environment variables or the live app's Secrets. The history holds one made-up connection string, in a test that checks the app never shows a database password (commit e5943fa, 2 December 2026; replaced on 3 December by a reserved `example.invalid` address). It never belonged to a real database.

Optional: to store the query log in PostgreSQL (enhancement 1), add a second line, `QUERY_DB_URL`, with your
database's connection string ([setup](docs/enhancement_query_store.md#setting-it-up)). Without it, the app stores the log in a
local SQLite file, `logs/queries.db`.

#### 3 · Run

| Windows | macOS / Linux |
|---|---|
| Double-click **`run_app.bat`** | `bash run_app.sh` |

The first start takes 2-3 minutes (it creates the environment and installs the pinned packages); later starts take seconds.
The app opens at http://localhost:8501.

The start script picks Python 3.12 (or 3.13) when the computer has it, and shows the version it uses. If an existing
`.venv` was made with Python 3.14 or newer, it builds a second environment, `.venv312`, with the older Python and uses
that one, so the document search works; `.venv` is kept. With only Python 3.14 installed, it says so and the rest of the
app runs.

<details>
<summary><b>Manual setup</b></summary>

```bash
python -m venv .venv
.venv\Scripts\activate            # macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m src.pipeline.run        # prepares the data and the quality report
streamlit run src/dashboard/page.py
```
</details>

#### Where the query log database is

| Where the app runs | Where each question and answer is stored |
|---|---|
| Online ([pricelens-bh.streamlit.app](https://pricelens-bh.streamlit.app)) | PostgreSQL on **Neon** (free plan, AWS US East), tables `sessions`, `questions`, `tool_calls`, `citations`. Its address and password are only in the app's Secrets and in members' `.streamlit/secrets.toml`, never on GitHub |
| On a computer, with `QUERY_DB_URL` set | The same Neon database |
| On a computer, without `QUERY_DB_URL` | SQLite: `logs/queries.db` in the project folder (git-ignored) |

**A copy to open on your own computer:** `python -m scripts.export_query_db` writes `logs/query_log_copy.zip`: the
whole database as one SQLite file with the same tables, one CSV per table, and a README. It is submitted on
Moodle, not GitHub, because it holds the questions people typed. Open the `.db` file with
[DB Browser for SQLite](https://sqlitebrowser.org) or Python, or analyse it with
`python -m scripts.analyse_query_log --file pricelens_query_log.db`.

## 🧭 How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/pipeline-dark.svg">
  <img src="docs/images/pipeline.svg" alt="Three iGA datasets flow through load.py, prepare.py and run.py into analytics.py, which feeds the dashboard (F2, F3), the model tools (F4, F6, F8) and the report export (F9); every part is built and tested" width="100%">
</picture>

One set of calculations feeds the dashboard, the model's tools and the report, so a figure is always computed
the same way. The model calls them through [`src/pipeline/tools.py`](src/pipeline/tools.py), which accepts what
users type ("transport", "Aug 2026") and tells apart "not in the sources" (decline) from "unclear request" (ask
again). When the sources don't hold a value, the tool declines instead of guessing.
Full details: [`docs/data_pipeline.md`](docs/data_pipeline.md).

## 💬 Question answering

Open the **Ask a question** tab and ask in plain English, for example *"How did transport prices change year on
year in July 2026?"*.

| | |
|---|---|
| **Model** | Gemini 3.5 Flash-Lite (`gemini-3.5-flash-lite`) through the Gemini API, free tier; temperature 0. Shown in the app. |
| **Numbers** | The model never sees the data. It calls the tools in [`src/pipeline/tools.py`](src/pipeline/tools.py), which compute every figure from the stored values, plus a `calculate` tool for gaps between figures. |
| **Checked** | Every number in an answer is matched against the tool results. A number that no tool returned is shown with a warning. |
| **Traceable** | Between the question and the answer, *How Gemini got this answer* shows, in the order it happened, Gemini's thinking in its own words (a summary Gemini returns when it thinks before answering), each tool Gemini called, with the calculation the tool's code ran and the stored values put in, for example `(104.3 − 104.4108) ÷ 104.4108 × 100 = −0.11%` (result in bold, built by code from the tool result, never by the model: [`src/dashboard/workings.py`](src/dashboard/workings.py)); then Gemini writing the answer, with the result of the number check. *Show the data each step returned* adds each call's arguments and the figures it returned. It opens by itself when the answer holds a calculation. |
| **Declines** | When the data does not hold the answer (forecasts, causes, shop prices, governorates, before 2010) it says *"This is not available in the sources."* |
| **Recorded** | Every question is saved to `logs/queries.jsonl` (one JSON line each) with the answer, citations, tool calls, response time, tokens and settings (F10), and stored in a database that survives restarts (enhancement 1). *Download this conversation's log* gives the same records for your own questions; `python -m scripts.analyse_query_log` analyses the whole record (totals only). |
| **Reproducible** | *Model and settings* in the Ask tab shows the model's name and every setting, and the one setting that differs between v1 and v2; a visitor can choose v2 for their own questions (F10). |
| **Report** | *Download the summary report* (sidebar, step 4): key figures for the current filters, two charts, the findings in plain words, and the last question with its answer and the document passages it cites (ask a question about the documents first, so the report includes passages). One HTML file; print it to save a PDF (F9). Below it, *Download the one-page brief (for managers)* puts the headline, the key figures and the answer with its sources on one A4 page (enhancement 3). |

Design decisions and the settings that v2 may change: [`docs/question_answering.md`](docs/question_answering.md).
Questions over the documents (F5, F7) and combined questions (F6) use the document search tool: see
[`docs/document_retrieval.md`](docs/document_retrieval.md).

## 📏 Evaluation and benchmark

31 test questions (16 development, 15 held-out), four configurations, the same model (Gemini 3.5 Flash-Lite,
temperature 0). Held-out questions were run once, after v2 was frozen. Full plan, metrics and failure analysis:
[`docs/evaluation_plan.md`](docs/evaluation_plan.md). Every answer and score:
[results workbook](results/IT8413%20-%20Group%20Project%20Test%20Set%20and%20Results%20%28G2%29.xlsx).

**Held-out questions (15)**

| Run | What the model gets | Accuracy | Refusal behaviour | Cost per 1,000 questions | Mean latency |
|---|---|---|---|---|---|
| Control | the question only | 20% | 53% | $0.68 | 3.5 s |
| Baseline | all sources pasted into the prompt | 80% | 80% | $71.28 | 43.7 s |
| v1 | the app: data tools + document search | 73% | 80% | $4.55 | 5.6 s |
| **v2** | v1 + search with the user's own question too | **87%** | **100%** | **$4.33** | **4.8 s** |
| NotebookLM (vendor benchmark) | its own notebook with the same 10 sources | 87% | 93% | free plan, capped | 39.8 s |

Cost uses Gemini 3.5 Flash-Lite paid-tier prices ($0.30 input / $2.50 output per 1M tokens, checked 28 Nov 2026).
NotebookLM's latency was timed with a stopwatch, and its token use is not shown, so its cost cannot be measured. The group chose PriceLens BH v2: the six criteria and the reasons are in [`docs/benchmark.md`](docs/benchmark.md). The three enhancements and their measured effects are in [`docs/enhancement_query_store.md`](docs/enhancement_query_store.md), [`docs/enhancement_refresh.md`](docs/enhancement_refresh.md) and [`docs/enhancement_brief.md`](docs/enhancement_brief.md).

<details>
<summary><b>Running the evaluation yourself</b></summary>

You need the Gemini key (step 2), Dataset 3 (step 1) and the documents (step 1b). Then:

```bash
python -m scripts.run_evaluation control     # or baseline, v1, v2
python -m scripts.run_evaluation all         # the four, one after the other
python -m scripts.run_evaluation v2 --only 2,13   # re-run some questions (a held-out one also needs --rerun-held-out)
python -m scripts.run_evaluation v2 --testset results/phrasing_check.csv --name v2-phrasing   # everyday-wording check
python -m scripts.run_evaluation v3 --split development   # v3 draft: only once V3_ASPECT is chosen (docs/question_answering.md)
python -m scripts.run_evaluation v3 --split held-out      # then, once v3 is frozen, its held-out questions once
python -m scripts.run_evaluation v4 --split development   # v4 draft (v3 at temperature 1.0): only after v3
```

The questions are read from `results/test_set.csv`. Each run writes:

| File | Holds | In git? |
|---|---|---|
| `results/final/<run>.csv` | one row per question, in the column order of the workbook's *Results* sheet | no |
| `results/final/<run>.jsonl` | the full record: tool calls, retrieved passages, tokens, settings | no (quotes document text) |
| `results/<run>.jsonl`, `results/<run>_scores.csv` | the same answers in the format of `scripts.failure_analysis` | no |

`<run>` is the configuration, or the `--name` given with another question file. Copy the CSV rows into the
workbook's *Results* sheet and score them there; rows of a `--name` run (Run label such as `v2-phrasing`) go in a
sheet of their own, so that *Results* holds the test set only. Every run writes the score
columns of `results/<run>_scores.csv` empty, so after scoring run `python -m scripts.scores_from_workbook all`
(and `v3` if v3 is run; a `--name` run is scored by hand in its own sheet);
then `python -m scripts.failure_analysis v1 --testset results/test_set.csv` runs the failure analysis on all
questions. Held-out questions are run once: the script refuses to run a held-out question again when its answer
is already saved (unless `--rerun-held-out`), so use the test set only for a final evaluation.
</details>

## 📚 Data

| # | Source (publisher: iGA) | Used for | Terms |
|---|---|---|---|
| 1 | [CPI - Division and Group - Index Number](https://www.data.gov.bh/explore/dataset/01-consumer-price-index-division-and-group-index-number/) | National index: overall + 68 categories | [Bahrain Open Government Data License](https://www.nea.gov.bh/Documents/OpenDataLicense.pdf) (v1.1) |
| 2 | [CPI, Division - Index Numbers by Nationality](https://www.data.gov.bh/explore/dataset/02-cpi-division-index-number-by-nationality/) | Bahraini vs non-Bahraini index | [Bahrain Open Government Data License](https://www.nea.gov.bh/Documents/OpenDataLicense.pdf) (v1.1) |
| 3 | [CPI Tables, Jan 2020 – Oct 2023](https://www.iga.gov.bh/en/Media/Others/Statistical%20Publications/Economic%20Statistics/CPI/CPI-Tables-%20Jan2020-Oct%202023.xlsx) (XLSX download) | Expenditure weights, headline 2011 – 2016 (2010 derived), cross-checks | iGA website Terms of Use (not redistributed) |

Datasets 1 – 2 cover **January 2017 – August 2026** (nationality figures from May 2019), as in the approved
proposal; Dataset 3 takes the overall index back to January 2011, and 2010 is derived from its 12-month changes.
Which values the pipeline changes, and why, is listed in [`docs/data_pipeline.md`](docs/data_pipeline.md); every
check is in [`docs/quality_report.md`](docs/quality_report.md); download dates, versions and terms of every
dataset **and of the seven documents** used for questions over documents are in [`docs/sources.md`](docs/sources.md).

> [!NOTE]
> Datasets provided by the Information & eGovernment Authority (iGA) via www.data.gov.bh are governed by the
> Bahrain Open Government Data License available at www.nea.gov.bh/Documents/OpenDataLicense.pdf. To the fullest
> extent permitted by law, the government is not liable for any damage or loss of any kind caused directly or
> indirectly by the use or availability of the datasets or any derived analyses or applications.
> Source: Information & eGovernment Authority (iGA), www.data.gov.bh; Datasets 1-2 extracted on 13/10/2026.
>
> Percentage changes, averages, rankings and contributions are computed by Group G2 from the published index
> numbers; they are not official iGA figures.
>
> The data were extracted under version 1.0 of the licence (20 May 2025); the statement above is the one set by
> version 1.1 (1 November 2026), checked on 03/12/2026. How each clause is met: [`docs/sources.md`](docs/sources.md).

<details>
<summary><b>🧪 Checking the results</b></summary>

```bash
python -m scripts.check_dev_answers   # development questions that use the data (33 checks)
python -m scripts.run_evaluation all  # final evaluation, all 31 test questions (see Evaluation)
python -m scripts.check_against_iga   # our % changes vs iGA's own published % changes
python -m scripts.measure_query_store # time each database save takes (enhancement 1)
python -m scripts.analyse_query_log --since 2026-12-05  # how the tool is used, online and locally (enhancement 1)
python -m scripts.refresh_sources     # compare Datasets 1-2 with what data.gov.bh publishes now (enhancement 2)
python -m scripts.measure_refresh     # does the refresh check find every change, and only real ones? (enhancement 2)
python -m scripts.measure_brief       # does the one-page brief keep the report's figures and sources, on one page? (enhancement 3)
python -m pytest -q                   # automated tests
```
</details>

<details>
<summary><b>📁 Project structure</b></summary>

```
data/raw/          source files (Dataset 3 added locally)
data/documents/    the seven documents and their prepared text (added locally, git-ignored)
src/pipeline/      data loading, preparation, calculations, the model's tools and the data refresh check
src/dashboard/     Streamlit dashboard: filters, charts, the "Ask a question" tab, the report and the one-page brief
src/qa/            questions over the data: Gemini, prompt, settings and the number check
src/documents/     document preparation, passages, search and citations
src/evaluation/    test set reader and failure analysis
scripts/           result checks, evaluation runs, Dataset 3 download, sources record, data refresh
results/           test set, results workbook, development-run scores
tests/             automated tests
docs/              data preparation, quality report, sources, images
run_app.bat/.sh    one-click start
.github/workflows/ weekly check of data.gov.bh for new or revised data (enhancement 2)
```

</details>

## 👥 Team

| Member | Leads |
|---|---|
| **Eman Khamdan** | Question answering over data (F4, F6, F8) · test set and evaluation runs · repository and credentials |
| **Fatema Alashiri** | Data pipeline and dashboard (F1 – F3) · query log and report export (F9, F10) · vendor benchmark · enhancements · presentation |
| **Abrar Alawadhi** | Document retrieval, citations and refusal (F5, F7) · sources file · failure analysis · responsible AI · project report |

<br>

<div align="center">
<sub>Built for IT8413 Generative AI for Data Insights · Bahrain Polytechnic · 2026</sub>
</div>
