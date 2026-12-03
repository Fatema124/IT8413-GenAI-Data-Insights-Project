# Enhancement 2: automated refresh of the published sources

Brief Section 10, item 7: an automated refresh that re-fetches the published sources and reports what changed.
Led by Fatema Alashiri, as set out in the proposal ("Enhancements (2), each with its measured effect").

## The need

Datasets 1 and 2 are published by iGA on [data.gov.bh](https://www.data.gov.bh) and updated every month. The
group downloaded them on 13 October 2026 (to September 2026), and the app answers from a fixed working copy to
August 2026 (`DATA_END` in [`src/pipeline/config.py`](../src/pipeline/config.py)), so that every answer and every
evaluation score can be reproduced.

Without a check, the group only learns that iGA published a new month, or revised an earlier one, by opening the
portal and comparing by hand. A revision is the more serious case: a past value that iGA corrects makes the app's
answer and the test set's ground truth differ from what iGA now publishes, and nothing in the app would show it.

The enhancement checks the portal every week, reports exactly what changed, and leaves the decision to update
with the group.

## Design

```mermaid
flowchart LR
    T["Every Monday, 07:41 Bahrain time<br/>(GitHub Actions)<br/>or the Run workflow button<br/>or a member's computer"] --> D["Download Datasets 1-2<br/>from data.gov.bh"]
    D -->|reply is a CSV| R["Read it with the<br/>pipeline's own rules"]
    D -->|portal unreachable<br/>or not a CSV| F["Result: failed<br/>the run shows red,<br/>GitHub emails the owner"]
    R -->|pipeline cannot read it| F
    R --> C["Compare with data/raw/<br/>row by row on<br/>(month, code, households)"]
    C --> P["Report<br/>results/refresh/ (.md, .json)<br/>and the run's summary"]
    P -->|new data or check needed| I["GitHub issue with the report<br/>(once per published version)"]
```

**Download** ([`src/pipeline/refresh.py`](../src/pipeline/refresh.py)). Each dataset is downloaded as CSV from the
portal's Explore API v2.1 export, with the older download link as a fallback; each address is tried twice, three
seconds apart. A reply that is a web page or an error message instead of a CSV is refused. The portal's own
description (number of records, last change) is read too, when available.

**Comparison.** The published file is read with the same functions the pipeline uses
([`src/pipeline/load.py`](../src/pipeline/load.py) and [`labels.py`](../src/pipeline/labels.py)), then compared
with our copy in `data/raw/`, row by row on the month, the COICOP code and the households:

| Reported as a change | Not a change |
|---|---|
| New rows, with their months | Rows in a different order |
| Revised values: same month, code and households, different number | The row number `N` renumbered |
| … inside the working copy (to August 2026) or after it | `;` instead of `,`, Windows line endings, no byte-order mark |
| … and whether the number shown at 1 decimal place changes | The same number written differently (below 0.000001, e.g. `95.31820218690697` as `95.318202186907`) |
| Rows no longer published | `1.1` written as `01.1`, or the headline's different labels |
| Renamed categories | A column exported with its field name instead of its label (`coicop_code` for `COICOP Code`) |
| Added or removed columns, repeated rows | |
| New rows in months we already have (a new series) | |

**Result.** Each dataset gets one of four results, and the check as a whole takes the most serious one:

| Result | Meaning |
|---|---|
| no change | The published file has the same data as our copy |
| new data | Only new rows, in months after our last one: a normal monthly release |
| check needed | Anything else: revisions, removed or renamed rows, changed columns, repeated rows, new series |
| failed | The file could not be downloaded or the pipeline cannot read it; nothing is compared |

**The report** says what changed and what to do, in plain words, lists the revised, removed and renamed rows
(the first 25 of each), and ends with the sources and the licence statement (licence clause 3.3(c)). It is
written to `results/refresh/refresh_<date>.md` and `.json`.

**Automatic** ([`.github/workflows/refresh-sources.yml`](../.github/workflows/refresh-sources.yml)). GitHub Actions
runs the check every Monday at 07:41 Bahrain time, and on demand with the **Run workflow** button. The report
appears as the run's summary. When the data changed, the workflow opens an issue labelled `data-refresh` with
the report, or comments on the open one; GitHub then emails the repository's watchers. A run that cannot reach
the portal fails, and GitHub emails the owner.

### Why it reports and never updates

The check never changes `data/raw/`, the prepared data or any other file. The working copy is fixed because the
evaluation scores, the test set's ground truths and the benchmark were all measured on it. Updating is the
group's decision, made with the report: replace the file in `data/raw/` with the downloaded copy, move
`DATA_END`, run the pipeline and the tests, and, if iGA revised values inside the working copy, recheck the
ground truths for those months first.

### Safeguards

| Risk | What happens |
|---|---|
| The portal is down, slow or blocks the request | Each address is tried twice with a 60-second limit; the result is *failed*, every attempt is listed in the report, nothing is compared or saved, and the script exits with 1 so the run shows as failed. |
| The portal answers with a web page or an error | The reply is refused as "not a CSV file". |
| iGA changes the file's format | The pipeline's own reader is used, so a file the pipeline could not read is reported as *failed*, with the reason, instead of being compared wrongly. |
| The same release is reported every week | Each report carries a fingerprint of the published files. The workflow comments only when the fingerprint is new, so one release gives one entry until the group updates the working copy. |
| The workflow changes the repository | It has read-only access to the code (`contents: read`) and may only open issues (`issues: write`); it contains no commit or push. |
| Load on the portal | One request per dataset per week (two with the description), identified by a `User-Agent` naming the project and its repository. |
| Licences | Datasets 1-2 are under the Bahrain Open Government Data License; the downloaded copies are kept in `data/refresh/`, which is not committed, and every report carries the licence statement. Dataset 3 and the documents are not checked: Dataset 3 is a fixed 2023 publication, and their terms do not allow redistribution. |

## Measurement

1. **Detection, offline and reproducible.** `python -m scripts.measure_refresh` runs the comparison on copies of
   the committed files (random seed 2026) and appends every count to
   [`results/refresh_measurements.csv`](../results/refresh_measurements.csv):
   1. *The September 2026 release, replayed.* Our copy is cut to August 2026, which is exactly the proposal's
      working copy (8,004 + 2,288 rows); the published file is the committed one. Expected: the 69 + 26 rows of
      September 2026 as new data, and nothing else.
   2. *Harmless differences only*: rows shuffled, `N` renumbered, `;` instead of `,`, 12 significant digits,
      Windows line endings, no byte-order mark. Expected: no change.
   3. *Planted changes*, written with the same harmless differences: a new month (October 2026, every series),
      6 revised values (5 inside the working copy and 1 in September 2026; from −2.0 to +5.0, including +0.0004,
      too small to change the number shown), 3 removed rows, 2 renamed categories, 1 added column and 2
      repeated rows, in each dataset. Expected: each one found, and nothing else.
   4. *Files the pipeline cannot use*: a web page instead of the CSV, and the value column renamed.
      Expected: *failed*, without comparing.
2. **Live check from a member's computer**: `python -m scripts.refresh_sources`, to see what data.gov.bh
   publishes now compared with our copy of 13 October 2026, and how long it takes.
3. **Live check on GitHub**: the workflow run with **Run workflow**, to confirm it reaches the portal from
   GitHub's servers and reports the same result.

## Results

### 1. Detection

Measured on 3 December 2026 with `scripts/measure_refresh.py`:

| Case | Dataset 1 | Dataset 2 | Result (both) |
|---|---|---|---|
| September 2026 release, replayed | 69 of 69 new rows, nothing else | 26 of 26 new rows, nothing else | new data, as expected |
| Harmless differences only | nothing reported | nothing reported | no change, as expected |
| Planted: new month (October 2026) | 69 of 69 rows | 26 of 26 rows | |
| Planted: revised values | 6 of 6 (5 of 5 inside the working copy; 5 of 5 that change the shown number) | 6 of 6 (5 of 5; 5 of 5) | |
| Planted: removed rows | 3 of 3 | 3 of 3 | |
| Planted: renamed categories | 2 of 2 | 2 of 2 | |
| Planted: added column | 1 of 1 | 1 of 1 | |
| Planted: repeated rows | 2 of 2 | 2 of 2 | check needed, as expected |
| A web page instead of the CSV | refused | refused | failed, as expected |
| Value column renamed | refused | refused | failed, as expected |

Every change was found: the 95 replayed rows of September 2026 and all 123 planted rows and columns, 218 in
all, with no false alarm, and all 10 cases got the expected result. The harmless differences, which include every value rewritten with fewer digits, were never
reported as revisions.

### 2. Live check from a member's computer

Run on 3 December 2026 at 14:58 with `python -m scripts.refresh_sources`
(report: [`results/refresh/refresh_2026-12-03.md`](../results/refresh/refresh_2026-12-03.md); it is kept as
the run wrote it, so it ends with the earlier wording of the licence statement. Reports from later runs carry
the version 1.1 statement, `config.ATTRIBUTION`, as in [`sources.md`](sources.md)):

| | Dataset 1 | Dataset 2 |
|---|---|---|
| Download | 1.53 s, 992 KB | 1.07 s, 316 KB |
| Portal: last modified | 30 Nov 2026, 13:01 (Bahrain time) | 30 Nov 2026, 13:01 |
| Rows: our copy → published | 8,073 → 8,142 | 2,314 → 2,340 |
| New rows | 69, all October 2026 | 26, all October 2026 |
| Revised values (inside the working copy) | 0 (0) | 0 (0) |
| Rows no longer published, renamed, repeated | 0, 0, 0 | 0, 0, 0 |
| Columns added | 1: the category name in Arabic (التصنيف الفردي بحسب الغرض الأقسام والمجموعات) | 1: the nationality in Arabic (الجنسية) |
| Result | check needed | check needed |

The whole check took 4.4 s. It found two real changes since the group's copy of 13 October 2026:

* **iGA published October 2026** (69 + 26 rows) and revised nothing earlier, so the app's answers, the test
  set's ground truths and the evaluation scores all still match what iGA publishes.
* **Both files gained a column**: the category name (Dataset 1) and the nationality (Dataset 2) in Arabic. The
  pipeline ignores these columns and reads both files as before, but a change of format is what the check is
  meant to report, so the result was *check needed* rather than *new data*.

### 3. Live check on GitHub

The workflow was run with **Run workflow** on 3 December 2026 at 15:06. From GitHub's servers it reached the
portal (downloads of 2.12 s and 1.29 s), reported the same result as the member's computer, and opened issue
#2, *Data refresh: check needed on data.gov.bh*, with the report.

### Effect

| | Before | With the enhancement |
|---|---|---|
| How the group learns of a new release or a revision | Only by opening the portal and comparing by hand | A report every Monday, and an issue when the data changed |
| Time to know | Until someone looks | At most 7 days: iGA published October 2026 on Monday 30 November at 13:01; the next scheduled run (Monday 7 December, 07:41) would report it |
| What is compared | – | Every published value (10,482 rows), in 4.4 s |
| Effect on the app | – | None: the working copy stays at August 2026 until the group decides to update |

## How to run it

```bash
python -m scripts.refresh_sources                      # download Datasets 1-2, compare, write results/refresh/
python -m scripts.refresh_sources --file D1=path.csv   # compare a file you already have instead
python -m scripts.measure_refresh                      # the detection measurement
```

On GitHub: **Actions → Check data.gov.bh for updates → Run workflow**.

Scheduled workflows run from the default branch. In a public repository GitHub disables them after 60 days
without activity; **Actions → Check data.gov.bh for updates → Enable workflow** turns the schedule back on.

## Files

| File | What it does |
|---|---|
| [`src/pipeline/refresh.py`](../src/pipeline/refresh.py) | Download, comparison, result and report |
| [`scripts/refresh_sources.py`](../scripts/refresh_sources.py) | The check, from the command line or GitHub Actions |
| [`.github/workflows/refresh-sources.yml`](../.github/workflows/refresh-sources.yml) | Every Monday and on demand; an issue when the data changed |
| [`scripts/measure_refresh.py`](../scripts/measure_refresh.py) | The detection measurement |
| [`tests/test_refresh.py`](../tests/test_refresh.py) | 14 tests: replay, harmless differences, planted changes, failures, report, workflow |
| `results/refresh/` | The reports of the live checks |
| `results/refresh_measurements.csv` | The detection measurement |
