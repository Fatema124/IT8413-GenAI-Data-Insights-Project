"""Copy the agreed scores from the results workbook into results/<run>_scores.csv.

    python -m scripts.scores_from_workbook v1
    python -m scripts.scores_from_workbook v2
    python -m scripts.scores_from_workbook all          # control, baseline, v1, v2
    python -m scripts.scores_from_workbook v3           # only if the v3 draft is run and its rows are scored
    python -m scripts.scores_from_workbook v4           # the same for the v4 draft

The group scores every answer in the Results sheet of the workbook (brief 7.3).
scripts/run_evaluation.py writes results/<run>_scores.csv with the answers but empty
score columns, and scripts/failure_analysis.py reads its scores from that file. Run
this after the group has agreed the marks, so that the failure analysis counts the
same failures as the workbook:

    python -m scripts.scores_from_workbook v1
    python -m scripts.failure_analysis v1 --testset results/test_set.csv

The workbook's labels are turned into the values src/evaluation/failures.py uses;
the workbook's failure category becomes the confirmed category and its Reasoning
the notes. A label that is not in the workbook's Lists sheet stops the script, so a
typing error cannot silently change a count.
"""
from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

from src.pipeline import config

RESULTS = config.REPO_ROOT / "results"
WORKBOOK = RESULTS / "IT8413 - Group Project Test Set and Results (G2).xlsx"
RUN_LABEL = {"control": "Control", "baseline": "Baseline", "v1": "v1", "v2": "v2", "v3": "v3", "v4": "v4"}
ALL = ("control", "baseline", "v1", "v2")                # what "all" copies: the four configurations

ACCURACY = {"correct": "correct", "partially correct": "partial", "incorrect": "incorrect"}
GROUNDEDNESS = {"grounded": "grounded", "ungrounded": "ungrounded", "not applicable": "n/a"}
REFUSAL = {"answered an answerable question": "appropriate", "correct refusal": "correct_refusal",
           "declined an answerable question": "wrong_refusal",
           "answered an unanswerable question": "wrong_answer"}
COMPLETENESS = {"complete": "complete", "partial": "partial", "not addressed": "not_addressed"}
AMBIGUOUS = "the question was ambiguous"
HEADER = ("Run", "QID", "Accuracy", "Groundedness", "Refusal behavior", "Completeness",
          "Failure category", "Reasoning")


def _label(table: dict, value, what: str, where: str) -> str:
    key = re.sub(r"\s+", " ", str(value or "")).strip().lower()
    if not key:
        return ""
    if key not in table:
        raise ValueError(f"{where}: unknown {what} {value!r} (expected one of {sorted(table)})")
    return table[key]


def qid(label) -> str:
    """'Q05' -> '5' (the numbering of results/test_set.csv). Any other label, such as a check-set
    question 'P08', gives '', so its scores can never land on a test-set question."""
    m = re.fullmatch(r"\s*[Qq](\d+)\s*", str(label or ""))
    return str(int(m.group(1))) if m else ""


def workbook_scores(rows: list[tuple], run: str) -> dict[str, dict]:
    """Scores of one run from the Results sheet rows (header first), by question number."""
    head = [str(c or "").strip() for c in rows[0]]
    missing = [h for h in HEADER if h not in head]
    if missing:
        raise ValueError(f"Results sheet: missing column(s) {missing}")
    col = {h: head.index(h) for h in HEADER}
    out = {}
    for n, row in enumerate(rows[1:], start=2):
        if str(row[col["Run"]] or "").strip() != RUN_LABEL[run]:
            continue
        q, where = qid(row[col["QID"]]), f"Results row {n}"
        if not q:
            continue
        category = re.sub(r"\s+", " ", str(row[col["Failure category"]] or "")).strip()
        out[q] = {"accuracy": _label(ACCURACY, row[col["Accuracy"]], "accuracy", where),
                  "groundedness": _label(GROUNDEDNESS, row[col["Groundedness"]], "groundedness", where),
                  "refusal": _label(REFUSAL, row[col["Refusal behavior"]], "refusal behaviour", where),
                  "completeness": _label(COMPLETENESS, row[col["Completeness"]], "completeness", where),
                  "ambiguous": "yes" if category.lower() == AMBIGUOUS else "",
                  "notes": str(row[col["Reasoning"]] or "").strip(),
                  "category": category}
    return out


def fill(scores_csv: Path, scores: dict[str, dict]) -> tuple[int, list[str]]:
    """Write the scores into the run's scores file. Returns (rows filled, questions not scored)."""
    with open(scores_csv, encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        fields, rows = list(reader.fieldnames or []), list(reader)
    for name in ("accuracy", "groundedness", "refusal", "completeness", "ambiguous", "notes", "category"):
        if name not in fields:
            fields.append(name)
    filled, unscored = 0, []
    for row in rows:
        s = scores.get(row["question"].strip())
        if not s or not s["accuracy"]:
            unscored.append(row["question"])
            continue
        row.update(s)
        filled += 1
    with open(scores_csv, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return filled, unscored


def read_results_sheet(path: Path) -> list[tuple]:
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    return [r for r in wb["Results"].iter_rows(values_only=True)]


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in (*RUN_LABEL, "all"):
        print(__doc__)
        return 2
    path = Path(argv[argv.index("--workbook") + 1]) if "--workbook" in argv else WORKBOOK
    sheet = read_results_sheet(path)
    for run in (ALL if argv[0] == "all" else (argv[0],)):
        target = RESULTS / f"{run}_scores.csv"
        if not target.exists():
            print(f"{target.name} not found: it is written by scripts/run_evaluation.py "
                  f"(git-ignored; ask Eman for it)")
            return 1
        filled, unscored = fill(target, workbook_scores(sheet, run))
        print(f"{run}: {filled} scored row(s) copied into {target.name}"
              + (f"; not scored in the workbook: Q{', Q'.join(unscored)}" if unscored else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
