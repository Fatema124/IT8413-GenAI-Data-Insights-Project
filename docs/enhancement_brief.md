# Enhancement 3: a one-page brief for managers

Brief Section 10: export of the report for a named audience. Led by Fatema Alashiri. The audience is the
department's managers and the Minister's office they answer.

## The need

PriceLens BH serves a consumer affairs department that answers ministers, journalists and members of the public
([`responsible_ai.md`](responsible_ai.md)). The summary report (F9) is the full record of a selection: the
selection, the index level and four kinds of change for each category, two charts, the findings in plain words,
the answer with every tool step, each passage quoted in full, the data notes, the model settings and the limits of
use. It is written for the person who checks the work, and it prints to 2 – 4 A4 pages (measured below).

A manager, or the Minister's office, needs the result on one page: what happened to prices, the key figures, the
answer to the question asked and where each part comes from. Without the brief, an employee cuts the report down
by hand each time. That takes time, and it can drop a figure, a source, or the statement the data licence
requires on any use of the data.

The brief is also the page most likely to be sent outside the department. The report quotes document passages so
that an answer can be checked, but the publishers' terms do not allow republishing them. The brief cites the
passages without quoting them.

## Design

`src/dashboard/brief.py` builds the brief from the report's own functions: `report.summary_frame` for the
figures, `report.findings` for the plain-words findings and `report.passages` for the cited passages. It
computes nothing new and makes no model call, so the brief and the report always agree. The report itself is
unchanged.

| Part of the summary report | In the brief |
|---|---|
| Your selection | One line under the title: households, period, latest month in the data |
| Key figures (index level, four changes, start of the period) | The three changes a manager reads: vs previous month, vs a year earlier, over your period. "Period from" is kept when a category's figures start later than the period, and the ⚠ note when a value differs from iGA's own table |
| In plain words | Every finding, word for word, as "The headline" |
| Two charts | Left out; they are in the report |
| Last question and its answer | The question and the answer, word for word. Each citation the answer writes in square brackets becomes a number, with the full citation listed once under "Sources" |
| How the figures were worked out | Left out; one line gives the result of the number check, or the app's own warning word for word |
| Document passages cited | Listed by citation and status (for example "changed by Law No. 28 of 2026"), not quoted |
| Data notes, model and settings | Left out; they are in the report |
| Before you quote a figure | The two points that matter before a page is sent on: check a figure against the iGA source before quoting it in a public reply, and, when documents are cited, that the brief is not legal advice |
| Licence statement and own-analysis label | Kept word for word |

**Numbered citations.** In the longest development answer (v2 Q02, 378 words), the same citation appears 17
times and makes up about a third of the words. A number in its place keeps every citation, in full, in the
"Sources" list, and leaves every other word of the answer as it was. The measurement checks both.

**One A4 page.** The body text is 10 pt and is never made smaller to fit, the figures table is 9 pt and the licence
statement 7 pt. An answer is never shortened, because a shortened answer can lose a condition. A very long answer
therefore runs onto a second page.

**In the app.** Sidebar step 4, *Report*: *Download the one-page brief (for managers)*, under *Download the
summary report*. Like the report, it is one HTML file that opens in any browser with no internet, and prints to
PDF from the browser. If the brief cannot be built, the dashboard says so and carries on.

## Measurement

For each case, the report and the brief are built from the same data and compared by
[`scripts/measure_brief.py`](../scripts/measure_brief.py):

1. **Agreement.** Every figure the brief shows is compared with the same cell of the report. Every finding and
   every passage the report lists must be in the brief. Every citation the answer writes must be in the
   numbered sources. The answer must read word for word as in the report once the numbers are put back.
2. **Length.** The words a reader sees, and the A4 pages when each file is printed with Chrome, as a user prints it
   (File > Print > Save as PDF), with the same paper and margins for both.

**Cases (100).**
- 36 selections with no question asked: 3 households × 4 periods (last 12 months, last 3 years, since April 2019,
  all years) × 3 category choices (the dashboard's default 4, the largest table the dashboard allows with 9 rows,
  and one category).
- 64 answer cases: the 32 development answers of v1 and v2 recorded in the results workbook, each with the default
  4 categories and with the largest table, for all households over the last 12 months.

The held-out answers are not used. The workbook records each answer's citations but not the passage text, so in
the answer cases the report would be longer in the app, where it quotes the passages. Its length there is a lower
bound.

## Results

Measured on 15 December 2026 (one row per case: [`results/brief_measurement.csv`](../results/brief_measurement.csv)).

| Measure | Result |
|---|---|
| Figures identical to the report | **1,794 of 1,794** |
| Findings kept, word for word | **388 of 388** |
| Document passages listed | **86 of 86** |
| Citations written in the answers, kept as numbered sources | **26 of 26** |
| Answers word for word as in the report | **64 of 64** |
| Words a reader sees, median | report 736, brief 393 (53%) |
| A4 pages | report median 3 (2 – 4); brief **1 page in 98 of 100** |

| Cases | Report, A4 pages | Brief on one page | Words, median (report → brief) |
|---|---|---|---|
| 36 selections | 2 – 3 (median 3) | 36 of 36 | 604 → 310 |
| 64 answers | 3 – 4 (median 3) | 62 of 64 | 797 → 432 |

The two exceptions are the same answer, v2 Q02, with each table size. It is the longest development answer: 378
words, mostly a 16-item list of what an instalment invoice must show. The brief keeps it whole rather than cut a
legal requirement or set the text below 10 pt, so it takes 2 pages, against 4 for the report.

**Effect.** The brief keeps every figure, finding, passage and citation of the report, with no error. A manager
gets them on one page in 98 of 100 cases, at about half the words. The 100 cases print to 102 pages as briefs and
300 as reports, and nothing has to be cut down by hand.

## How to run it

```bash
python -m scripts.measure_brief             # all 100 cases; writes results/brief_measurement.csv (about 5 minutes)
python -m scripts.measure_brief --no-pages  # without a browser: agreement and words only
python -m pytest tests/test_brief.py -q     # 15 tests
```

The page count uses Chrome or Edge when one is installed, or the browser named in the `PRICELENS_BROWSER`
environment variable.

## Files

| File | What it does |
|---|---|
| [`src/dashboard/brief.py`](../src/dashboard/brief.py) | Builds the brief from the report's own functions; numbers the answer's citations |
| [`src/dashboard/page.py`](../src/dashboard/page.py) | The download button, under the summary report (sidebar step 4) |
| [`scripts/measure_brief.py`](../scripts/measure_brief.py) | The measurement above |
| [`results/brief_measurement.csv`](../results/brief_measurement.csv) | One row per case |
| [`tests/test_brief.py`](../tests/test_brief.py) | 15 tests: agreement with the report, the numbered citations, every kind of answer, the page in the app, one A4 page |
