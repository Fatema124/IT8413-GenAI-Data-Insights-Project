"""Measure enhancement 2 (automated refresh): does the comparison find every change, and only real ones?

    python -m scripts.measure_refresh

Works offline, on copies of the committed files in data/raw/, so the result is reproducible (seed 2026).
Each case writes a "published" file, runs the same comparison as the weekly check
(src/pipeline/refresh.py) and counts what it found against what was planted.

  1. September 2026 release, replayed. Our copy is cut to August 2026, which is exactly the proposal's working
     copy (8,004 + 2,288 rows); the published file is the committed one. The check should report the
     69 + 26 rows of September 2026 as new data, and nothing else.
  2. Harmless differences only: rows shuffled, the row number "N" renumbered, ';' instead of ',', values
     rewritten with 12 significant digits, Windows line endings, no byte-order mark. Expected: no change.
  3. Planted changes, on top of the harmless differences: a new month (October 2026, every series),
     6 revised values (5 inside the working copy, one in September 2026; from -2.0 to +5.0, including
     +0.0004, too small to change the number shown at 1 d.p.), 3 removed rows, 2 renamed categories,
     1 added column and 2 repeated rows. Expected: each one found, nothing else reported.
  4. Files the pipeline cannot use: a web page instead of a CSV, and the value column renamed.
     Expected: the check reports "failed" and does not compare.

Results are appended to results/refresh_measurements.csv (one row per case, dataset and kind of change).
"""
from __future__ import annotations

import argparse
import csv
import io
import random
import tempfile
import time
from datetime import datetime
from pathlib import Path

from src.pipeline import config, labels, load
from src.pipeline import refresh as R

RESULTS = config.REPO_ROOT / "results" / "refresh_measurements.csv"
FIELDS = ["measured_at", "case", "dataset", "change", "planted", "found", "missed", "false_alarms",
          "result", "expected_result", "seconds"]
SEED = 2026
DELTAS = [+0.1, -0.1, +0.5, -2.0, +0.0004, +5.0]          # the last one is planted in September 2026
CHANGES = ["new_rows", "revised", "revised_in_working_copy", "removed_rows", "relabelled", "columns_added",
           "duplicates", "new_rows_in_existing_months", "columns_removed"]


# --------------------------------------------------------------------------
# Reading and writing the files as text rows
# --------------------------------------------------------------------------
def read_rows(path: Path) -> tuple[list[str], list[list[str]]]:
    rows = list(csv.reader(io.StringIO(Path(path).read_text(encoding="utf-8-sig"))))
    return rows[0], rows[1:]


def write_rows(path: Path, header: list[str], rows: list[list[str]], sep: str = ",", bom: bool = True,
               crlf: bool = False) -> Path:
    with open(path, "w", encoding="utf-8-sig" if bom else "utf-8", newline="") as fh:
        w = csv.writer(fh, delimiter=sep, lineterminator="\r\n" if crlf else "\n")
        w.writerow(header)
        w.writerows(rows)
    return path


class Columns:
    def __init__(self, header: list[str]):
        h = [load.normalise_header(c) for c in header]
        self.n = h.index("n") if "n" in h else None
        self.year, self.month = h.index("year"), h.index("month")
        self.code = next(i for i, c in enumerate(h) if "code" in c)
        self.name = next(i for i, c in enumerate(h) if "division" in c and "code" not in c)
        self.value = next(i for i, c in enumerate(h) if c in {"point", "points", "value", "index number"})

    def period(self, row: list[str]) -> str:
        return f"{int(row[self.year]):04d}-{load.parse_month(row[self.month]):02d}"


# --------------------------------------------------------------------------
# The cases
# --------------------------------------------------------------------------
def harmless(header: list[str], rows: list[list[str]], rng: random.Random) -> list[list[str]]:
    """The same data written differently: shuffled, renumbered, 12 significant digits."""
    c = Columns(header)
    out = [list(r) for r in rows]
    rng.shuffle(out)
    for i, r in enumerate(out, start=1):
        if c.n is not None:
            r[c.n] = str(len(out) - i + 1)
        try:
            r[c.value] = f"{float(r[c.value]):.12g}"
        except ValueError:
            pass
    return out


def plant(source: str, header: list[str], rows: list[list[str]], rng: random.Random) -> tuple[list[str], list[list[str]], dict]:
    """Plant known changes; return the new header and rows and what was planted (the expected counts)."""
    c = Columns(header)
    rows = [list(r) for r in rows]
    last = max(c.period(r) for r in rows)                          # September 2026
    usable = [i for i, r in enumerate(rows)
              if float(r[c.value] or 0) > 0 and labels.resolve_code(r[c.code], r[c.name]) != config.HEADLINE_CODE]
    in_wc = [i for i in usable if c.period(rows[i]) <= config.DATA_END]
    after = [i for i in usable if c.period(rows[i]) > config.DATA_END]
    picks = rng.sample(in_wc, 5 + 3 + 2 + 2) + rng.sample(after, 1)
    revise = picks[:5] + picks[-1:]
    remove, relabel, repeat = picks[5:8], picks[8:10], picks[10:12]

    expected = {k: 0 for k in CHANGES}
    shown = 0
    for i, delta in zip(revise, DELTAS, strict=True):
        old = float(rows[i][c.value])
        new = round(old + delta, 10)
        shown += round(old, config.DISPLAY_DECIMALS) != round(new, config.DISPLAY_DECIMALS)
        rows[i][c.value] = repr(new)
    expected["revised"] = len(revise)
    expected["revised_in_working_copy"] = sum(c.period(rows[i]) <= config.DATA_END for i in revise)
    expected["revised_shown_changes"] = shown
    for i in relabel:
        rows[i][c.name] = rows[i][c.name].strip() + " (new name)"
    expected["relabelled"] = len(relabel)
    repeated = [list(rows[i]) for i in repeat]
    expected["duplicates"] = len(repeated)

    october = []                                                   # a new monthly release
    for r in rows:
        if c.period(r) == last:
            n = list(r)
            n[c.month] = "10 October"
            n[c.value] = repr(round(float(r[c.value] or 0) * 1.002, 10)) if r[c.value] else r[c.value]
            october.append(n)
    expected["new_rows"] = len(october)
    expected["removed_rows"] = len(remove)
    rows = [r for i, r in enumerate(rows) if i not in set(remove)] + october + repeated

    header = header + ["Notes"]                                    # an added column
    rows = [r + [""] for r in rows]
    expected["columns_added"] = 1
    return header, rows, expected


def found_counts(r: dict) -> dict:
    return {k: (len(r[k]) if isinstance(r.get(k), list) else int(r.get(k, 0) or 0)) for k in CHANGES}


def run_case(case: str, source: str, ours: Path, published: Path, expected: dict, expected_result: str) -> list[dict]:
    start = time.perf_counter()
    r = R.check(source, published, ours=ours)
    seconds = round(time.perf_counter() - start, 3)
    rows = []
    found = found_counts(r) if r["result"] != R.FAILED else {k: 0 for k in CHANGES}
    for k in (CHANGES if expected_result != R.FAILED else []):     # an unusable file: only its result counts
        planted, got = expected.get(k, 0), found[k]
        if planted == 0 and got == 0 and k not in ("new_rows", "revised", "removed_rows"):
            continue                                               # keep the table short
        rows.append({"case": case, "dataset": source, "change": k, "planted": planted, "found": got,
                     "missed": max(planted - got, 0), "false_alarms": max(got - planted, 0),
                     "result": r["result"], "expected_result": expected_result, "seconds": seconds})
    if r["result"] == R.FAILED or expected_result == R.FAILED:
        rows.append({"case": case, "dataset": source, "change": "result", "planted": 1, "found":
                     int(r["result"] == expected_result), "missed": int(r["result"] != expected_result),
                     "false_alarms": 0, "result": r["result"], "expected_result": expected_result,
                     "seconds": seconds})
    if "revised_shown_changes" in expected and r["result"] != R.FAILED:
        rows.append({"case": case, "dataset": source, "change": "revised_shown_changes",
                     "planted": expected["revised_shown_changes"], "found": r["revised_shown_changes"],
                     "missed": max(expected["revised_shown_changes"] - r["revised_shown_changes"], 0),
                     "false_alarms": max(r["revised_shown_changes"] - expected["revised_shown_changes"], 0),
                     "result": r["result"], "expected_result": expected_result, "seconds": seconds})
    return rows


def measure(folder: Path | None = None) -> list[dict]:
    folder = Path(folder or tempfile.mkdtemp(prefix="measure-refresh-"))
    rng = random.Random(SEED)
    out: list[dict] = []
    for source in ("D1", "D2"):
        committed = R.our_copy_path(source)
        header, rows = read_rows(committed)
        c = Columns(header)
        cut_rows = [r for r in rows if c.period(r) <= config.DATA_END]
        cut = write_rows(folder / f"{source}_to_aug2026.csv", header, cut_rows)
        sept = len(rows) - len(cut_rows)

        # 1. The September 2026 release, replayed
        out += run_case("1 September 2026 release", source, cut, committed, {"new_rows": sept}, R.NEW_DATA)

        # 2. Harmless differences only
        plain = write_rows(folder / f"{source}_harmless.csv", header, harmless(header, rows, rng),
                           sep=";", bom=False, crlf=True)
        out += run_case("2 Harmless differences only", source, committed, plain, {}, R.NO_CHANGE)

        # 3. Planted changes, written with the harmless differences too
        h3, r3, expected = plant(source, header, rows, rng)
        planted = write_rows(folder / f"{source}_planted.csv", h3, harmless(h3, r3, rng), sep=";", bom=False,
                             crlf=True)
        out += run_case("3 Planted changes", source, committed, planted, expected, R.ATTENTION)

        # 4. Files the pipeline cannot use
        page = folder / f"{source}_web_page.csv"
        page.write_text("<!DOCTYPE html><html><body>Service unavailable</body></html>", encoding="utf-8")
        out += run_case("4a A web page instead of the CSV", source, committed, page, {}, R.FAILED)
        renamed = list(header)
        renamed[c.value] = "Amount"
        bad = write_rows(folder / f"{source}_renamed.csv", renamed, rows)
        out += run_case("4b Value column renamed", source, committed, bad, {}, R.FAILED)
    return out


def write(rows: list[dict]) -> None:
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    new = not RESULTS.exists()
    stamp = datetime.now(R.BAHRAIN).strftime("%Y-%m-%d %H:%M")
    with RESULTS.open("a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        if new:
            w.writeheader()
        for r in rows:
            w.writerow({"measured_at": stamp, **r})


def summary(rows: list[dict]) -> dict:
    planted = sum(r["planted"] for r in rows if r["change"] not in ("result", "revised_in_working_copy",
                                                                     "revised_shown_changes"))
    found = sum(min(r["found"], r["planted"]) for r in rows if r["change"] not in (
        "result", "revised_in_working_copy", "revised_shown_changes"))
    false_alarms = sum(r["false_alarms"] for r in rows)
    results_ok = sum(1 for r in rows if r["change"] == "result" and r["found"] == 1)
    results_all = sum(1 for r in rows if r["change"] == "result")
    verdicts = {(r["case"], r["dataset"]): r["result"] == r["expected_result"] for r in rows}
    return {"planted": planted, "found": found, "false_alarms": false_alarms,
            "cases_right": sum(verdicts.values()), "cases": len(verdicts),
            "unusable_files_refused": f"{results_ok} of {results_all}"}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-write", action="store_true", help="print only; do not add to the results file")
    args = ap.parse_args(argv)
    rows = measure()
    width = max(len(r["case"]) for r in rows)
    print(f"{'case':{width}}  set  {'change':27} planted  found  missed  false alarms  result")
    for r in rows:
        print(f"{r['case']:{width}}  {r['dataset']}   {r['change']:27} {r['planted']:7}  {r['found']:5}  "
              f"{r['missed']:6}  {r['false_alarms']:12}  {r['result']}"
              + ("" if r["result"] == r["expected_result"] else f"  (expected {r['expected_result']})"))
    s = summary(rows)
    times = sorted({(r["case"], r["dataset"]): r["seconds"] for r in rows}.values())
    print(f"\nChanges found: {s['found']} of {s['planted']} · false alarms: {s['false_alarms']} · "
          f"right result in {s['cases_right']} of {s['cases']} cases · unusable files refused: "
          f"{s['unusable_files_refused']} · each comparison took {times[0]:.2f}-{times[-1]:.2f} s")
    if not args.no_write:
        write(rows)
        print(f"Added to {R._relative(RESULTS)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
