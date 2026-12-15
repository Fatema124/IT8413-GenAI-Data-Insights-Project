"""Enhancement 2: automated refresh of the published sources (brief Section 10, item 7).

Datasets 1 and 2 are published on www.data.gov.bh and updated by iGA every month. This module downloads
both again, compares them with the copies in data/raw/ and reports what changed:

  * new rows, and the months they belong to (a new monthly release);
  * revised values: the same month, category and households with a different published number, and
    whether the month is inside the working copy that the app answers from and the test set was built
    on (config.DATA_END), and whether the number shown at 1 decimal place changes;
  * removed rows, renamed categories, added or removed columns, and duplicate rows;
  * whether the pipeline can still read the published file at all.

It never changes data/raw/ or the prepared data. The working copy is fixed so every answer and every
evaluation score stays reproducible; updating it is a decision for the group, made with this report.

    python -m scripts.refresh_sources          # download, compare, write results/refresh/
    .github/workflows/refresh-sources.yml      # the same, every Monday, with an issue when data changed

Comparison rules
  * Rows are matched on (month, COICOP code, households), never on line position or the file's own
    row number "N", so a different row order or numbering is not a change.
  * Codes are read with the pipeline's own rules (src/pipeline/labels.py), so '1.1' and '01.1' are the
    same code, as are the headline's different labels.
  * Values are compared as numbers. A difference below TOLERANCE is number formatting (for example
    95.31820218690697 written as 95.318202186907), not a revision.
  * Column names are compared ignoring case, spaces, line breaks and punctuation, so the same column
    exported with its label or with its field name is not a change.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import re
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from . import config, labels, load

PORTAL = "https://www.data.gov.bh"
DATASET_IDS = {                                  # data.gov.bh dataset identifiers (config.SOURCES urls)
    "D1": "01-consumer-price-index-division-and-group-index-number",
    "D2": "02-cpi-division-index-number-by-nationality",
}
USER_AGENT = ("PriceLens-BH-refresh/1.0 (IT8413 student project; "
              "+https://github.com/Fatema124/IT8413-GenAI-Data-Insights-Project)")
TIMEOUT_S = 60                                   # per request
ATTEMPTS = 2                                     # per address, 3 seconds apart
TOLERANCE = 1e-6                                 # smaller differences are number formatting
DOWNLOAD_DIR = config.REPO_ROOT / "data" / "refresh"      # downloaded copies (not committed)
REPORT_DIR = config.REPO_ROOT / "results" / "refresh"     # reports (committed as evidence)
BAHRAIN = timezone(timedelta(hours=3), "Bahrain")         # no daylight saving; no tz database needed
KEYS = ["period", "code", "population"]
LIST_LIMIT = 25                                  # rows listed per dataset and kind in the report

NO_CHANGE, NEW_DATA, ATTENTION, FAILED = "no change", "new data", "check needed", "failed"
SEVERITY = {NO_CHANGE: 0, NEW_DATA: 1, ATTENTION: 2, FAILED: 3}


# --------------------------------------------------------------------------
# Downloading
# --------------------------------------------------------------------------
def export_urls(source: str) -> list[str]:
    """Where the CSV is downloaded from: the Explore API v2.1 export, then the older download link."""
    ds = DATASET_IDS[source]
    return [f"{PORTAL}/api/explore/v2.1/catalog/datasets/{ds}/exports/csv?delimiter=%2C&use_labels=true",
            f"{PORTAL}/explore/dataset/{ds}/download/?format=csv&use_labels_for_header=true&csv_separator=%2C"]


def metadata_url(source: str) -> str:
    return f"{PORTAL}/api/explore/v2.1/catalog/datasets/{DATASET_IDS[source]}"


def _get(url: str, timeout: float) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/csv, application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _looks_like_csv(data: bytes) -> bool:
    head = data[:2000].lstrip(b"\xef\xbb\xbf \r\n\t").lower()
    return bool(head) and not head.startswith((b"<", b"{")) and (b"," in head or b";" in head)


@dataclass
class Download:
    source: str
    data: bytes | None = None
    url: str = ""
    seconds: float = 0.0
    error: str = ""
    attempts: list[str] = field(default_factory=list)


def download(source: str, timeout: float = TIMEOUT_S, attempts: int = ATTEMPTS, pause_s: float = 3.0) -> Download:
    """Download one dataset as CSV. Never raises: a failure is returned in Download.error."""
    out = Download(source)
    start = time.perf_counter()
    for url in export_urls(source):
        for n in range(1, attempts + 1):
            try:
                data = _get(url, timeout)
                if not _looks_like_csv(data):
                    raise ValueError("the reply is not a CSV file")
                out.data, out.url = data, url
                out.seconds = time.perf_counter() - start
                return out
            except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
                reason = getattr(exc, "reason", None) or exc
                out.attempts.append(f"{url.split('?')[0]} (attempt {n}): {exc.__class__.__name__}: {reason}")
                if n < attempts:
                    time.sleep(pause_s)
    out.seconds = time.perf_counter() - start
    out.error = out.attempts[-1] if out.attempts else "no address tried"
    return out


def portal_info(source: str, timeout: float = 30) -> dict:
    """What the portal says about the dataset (record count, last change). {} if it cannot be read."""
    try:
        meta = json.loads(_get(metadata_url(source), timeout))
    except Exception:                            # optional: the comparison does not depend on it
        return {}
    default = (meta.get("metas") or {}).get("default") or {}
    return {k: default.get(k) for k in ("records_count", "modified", "data_processed", "metadata_processed")
            if default.get(k) is not None}


# --------------------------------------------------------------------------
# Reading, with the pipeline's own rules
# --------------------------------------------------------------------------
def canonical_column(name: str) -> str:
    """'COICOP \\nDivision & Group' and 'coicop_division_group' -> 'coicopdivisiongroup'."""
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def _to_number(values: pd.Series) -> pd.Series:
    text = values.astype(str).str.replace(",", "", regex=False).str.strip()
    return pd.to_numeric(text.where(~text.isin(["", "-", "..", "n/a", "NA", "nan", "None"])), errors="coerce")


def header(path: Path) -> list[str]:
    """The file's column names as published (line breaks become spaces)."""
    text = Path(path).read_text(encoding="utf-8-sig")
    try:
        sep = csv.Sniffer().sniff(text[:5000], delimiters=";,\t").delimiter
    except csv.Error:
        sep = ";" if text[:5000].count(";") > text[:5000].count(",") else ","
    first = next(csv.reader(io.StringIO(text), delimiter=sep), [])
    return [re.sub(r"\s+", " ", c).strip() for c in first]


def read(source: str, path: Path) -> tuple[pd.DataFrame, list[str]]:
    """One row per (month, code, households), and the file's column names.

    Raises load.SourceFormatError (or ValueError) when the pipeline could not read the file.
    """
    columns = header(path)
    raw = load.load_d1(path) if source == "D1" else load.load_d2(path)
    names = raw["raw_name"].map(lambda v: labels.clean_name(v, fix_spelling=False))
    if "raw_nationality" in raw:
        key = raw["raw_nationality"].astype(str).str.strip().str.lower().str.replace("_", " ")
        population = key.map(config.NATIONALITY_MAP).fillna(raw["raw_nationality"].astype(str).str.strip())
    else:
        population = pd.Series(config.NATIONAL, index=raw.index)
    rows = pd.DataFrame({
        "period": raw["period"].dt.strftime("%Y-%m"),
        "code": [labels.resolve_code(c, n) or str(c).strip() for c, n in zip(raw["raw_code"], names, strict=True)],
        "population": population.astype(str),
        "label": names.astype(str),
        "value": _to_number(raw["raw_value"]),
        "raw_value": raw["raw_value"].astype(str).str.strip(),
    })
    return rows, columns


# --------------------------------------------------------------------------
# Comparing
# --------------------------------------------------------------------------
def _span(periods) -> str:
    periods = sorted(set(periods))
    if not periods:
        return "none"
    first, last = (pd.Timestamp(p) for p in (periods[0], periods[-1]))
    return f"{first:%b %Y}" if first == last else f"{first:%b %Y} – {last:%b %Y}"


def _month_counts(periods: pd.Series) -> dict[str, int]:
    return {str(k): int(v) for k, v in periods.value_counts().sort_index().items()}


def compare(source: str, old: pd.DataFrame, new: pd.DataFrame,
            old_columns: list[str] | None = None, new_columns: list[str] | None = None) -> dict:
    """Everything that differs between our copy (old) and the published file (new)."""
    end = config.DATA_END
    dup_new = int(new.duplicated(KEYS).sum())
    o = old.drop_duplicates(KEYS, keep="last").set_index(KEYS)
    n = new.drop_duplicates(KEYS, keep="last").set_index(KEYS)
    added = n.loc[n.index.difference(o.index)].reset_index()
    removed = o.loc[o.index.difference(n.index)].reset_index()
    both = o.merge(n, how="inner", left_index=True, right_index=True, suffixes=("_old", "_new")).reset_index()

    vo, vn = both["value_old"], both["value_new"]
    missing_changed = vo.isna() != vn.isna()
    moved = (vn - vo).abs() > TOLERANCE
    revised = both[missing_changed | moved.fillna(False)].copy()
    revised["difference"] = revised["value_new"] - revised["value_old"]
    revised["shown_changes"] = revised["value_old"].round(config.DISPLAY_DECIMALS).ne(
        revised["value_new"].round(config.DISPLAY_DECIMALS))
    revised["in_working_copy"] = revised["period"] <= end
    relabelled = both[both["label_old"] != both["label_new"]]

    old_months, new_months = set(old["period"]), set(new["period"])
    later_months = sorted(m for m in new_months - old_months if m > max(old_months, default=""))
    added_new_months = added[added["period"].isin(later_months)]
    added_old_months = added[~added["period"].isin(later_months)]

    cols_old = {canonical_column(c): c for c in (old_columns or [])}
    cols_new = {canonical_column(c): c for c in (new_columns or [])}
    columns_added = [cols_new[k] for k in cols_new if old_columns is not None and k not in cols_old]
    columns_removed = [cols_old[k] for k in cols_old if new_columns is not None and k not in cols_new]

    def listing(frame: pd.DataFrame, kind: str) -> list[dict]:
        cols = {"added": ["period", "code", "population", "label", "raw_value"],
                "removed": ["period", "code", "population", "label", "raw_value"],
                "revised": ["period", "code", "population", "label_new", "raw_value_old", "raw_value_new",
                            "difference", "shown_changes", "in_working_copy"],
                "relabelled": ["period", "code", "population", "label_old", "label_new"]}[kind]
        rows = frame.sort_values(["period", "code", "population"])[cols].head(LIST_LIMIT)
        return [{k: _plain(v) for k, v in r.items()} for r in rows.to_dict("records")]

    result = {
        "dataset": source,
        "title": config.SOURCES[source]["title"],
        "our_copy": {"rows": len(old), "months": _span(old["period"]), "last": max(old_months, default=None)},
        "published": {"rows": len(new), "months": _span(new["period"]), "last": max(new_months, default=None)},
        "new_rows": len(added),
        "new_months": later_months,
        "new_rows_by_month": _month_counts(added_new_months["period"]),
        "new_rows_in_existing_months": len(added_old_months),
        "revised": len(revised),
        "revised_in_working_copy": int(revised["in_working_copy"].sum()),
        "revised_shown_changes": int(revised["shown_changes"].sum()),
        "removed_rows": len(removed),
        "removed_in_working_copy": int((removed["period"] <= end).sum()),
        "relabelled": len(relabelled),
        "columns_added": columns_added,
        "columns_removed": columns_removed,
        "duplicates": dup_new,
        "lists": {"added": listing(added, "added"), "revised": listing(revised, "revised"),
                  "removed": listing(removed, "removed"), "relabelled": listing(relabelled, "relabelled")},
    }
    result["result"] = verdict(result)
    return result


def _plain(v):
    """A JSON-friendly value: numpy bools and numbers become Python ones, missing becomes None."""
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    if hasattr(v, "item"):                       # numpy scalar
        v = v.item()
    return round(v, 6) if isinstance(v, float) else v


def verdict(r: dict) -> str:
    """No change; new data (only new rows in months after our last one); or check needed (anything else)."""
    if r.get("error"):
        return FAILED
    attention = (r["revised"] or r["removed_rows"] or r["relabelled"] or r["columns_added"] or r["columns_removed"]
                 or r["duplicates"] or r["new_rows_in_existing_months"])
    if attention:
        return ATTENTION
    return NEW_DATA if r["new_rows"] else NO_CHANGE


def failed(source: str, message: str, dl: Download | None = None) -> dict:
    return {"dataset": source, "title": config.SOURCES[source]["title"], "result": FAILED, "error": message,
            "attempts": dl.attempts if dl else []}


# --------------------------------------------------------------------------
# One full check
# --------------------------------------------------------------------------
def our_copy_path(source: str) -> Path:
    return config.RAW_DIR / config.RAW_FILES[source]


def check(source: str, published: Path, ours: Path | None = None) -> dict:
    """Compare a published file with our copy. Never raises: an unreadable file gives result 'failed'."""
    ours = ours or our_copy_path(source)
    try:
        old, old_cols = read(source, ours)
    except Exception as exc:
        return failed(source, f"our copy {ours.name} could not be read: {exc}")
    try:
        new, new_cols = read(source, published)
    except Exception as exc:                     # columns renamed, file truncated, not a CSV ...
        r = failed(source, f"the pipeline cannot read the published file: {exc}")
        r["pipeline_reads_it"] = False
        return r
    r = compare(source, old, new, old_cols, new_cols)
    r["pipeline_reads_it"] = True
    return r


def run(sources: tuple[str, ...] = ("D1", "D2"), files: dict[str, Path] | None = None,
        save_dir: Path | None = DOWNLOAD_DIR, timeout: float = TIMEOUT_S) -> dict:
    """Download (or take from `files`) each dataset, compare it with our copy and return the report data."""
    started = datetime.now(BAHRAIN)
    t0 = time.perf_counter()
    results = []
    for source in sources:
        dl, info, saved = None, {}, None
        if files and source in files:            # a file given by hand (measurements, tests)
            path = Path(files[source])
            data, origin = path.read_bytes(), _relative(path)
        else:
            dl = download(source, timeout=timeout)
            if dl.data is None:
                results.append(failed(source, f"download failed: {dl.error}", dl))
                continue
            data, origin = dl.data, dl.url
            info = portal_info(source)
            folder = save_dir if save_dir is not None else Path(tempfile.mkdtemp(prefix="pricelens-refresh-"))
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / f"{started:%Y-%m-%d}_{config.RAW_FILES[source]}"
            path.write_bytes(data)
            saved = path if save_dir is not None else None
        r = check(source, path)
        r.update({"from": origin, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                  "download_s": round(dl.seconds, 2) if dl else None, "portal": info,
                  "saved_as": _relative(saved)})
        results.append(r)
    overall = max((r["result"] for r in results), key=SEVERITY.get, default=NO_CHANGE)
    prints = "".join(r.get("sha256", "-") for r in results)
    return {"checked_at": started.isoformat(timespec="seconds"), "portal": PORTAL, "data_end": config.DATA_END,
            "mode": "files" if files else "download", "result": overall,
            "seconds": round(time.perf_counter() - t0, 2),
            "fingerprint": hashlib.sha256(prints.encode()).hexdigest()[:16],   # same files -> same fingerprint
            "datasets": results}


def _relative(path: Path | None) -> str | None:
    if path is None:
        return None
    try:
        return path.resolve().relative_to(config.REPO_ROOT).as_posix()
    except ValueError:
        return str(path)


# --------------------------------------------------------------------------
# The report
# --------------------------------------------------------------------------
def _month(p: str | None) -> str:
    return f"{pd.Timestamp(p):%b %Y}" if p else "–"


def _n(x) -> str:
    return f"{x:,}" if isinstance(x, int) else str(x)


def _cell(text) -> str:
    """Text for a Markdown table cell: '|' and '*' (as in 'Accomodation Services**') shown as typed."""
    return str(text).replace("\\", "\\\\").replace("|", "\\|").replace("*", "\\*").replace("_", "\\_")


def advice(report: dict) -> list[str]:
    """What the group should do, in plain words."""
    end = _month(report["data_end"])
    out = []
    for r in report["datasets"]:
        name = config.SOURCE_NAMES[r["dataset"]]
        if r["result"] == FAILED:
            if r["error"].startswith("download failed"):
                why = ("data.gov.bh could not be reached or did not return a CSV file (the attempts are listed "
                       "below). Nothing was compared; run the check again later, and if it keeps failing, open "
                       "the dataset page to see whether the dataset moved")
            else:
                why = f"{r['error']}. Compare the published file's columns with the pipeline's rules in src/pipeline/load.py"
            out.append(f"**{name}:** the check could not be completed: {why}.")
            continue
        if r["result"] == NO_CHANGE:
            out.append(f"**{name}:** no change. Nothing to do.")
            continue
        if r["new_rows"] and r["new_months"]:
            months = ", ".join(_month(m) for m in r["new_months"])
            out.append(f"**{name}:** {r['new_rows']:,} new rows for {months}. The app keeps answering from its "
                       f"working copy (to {end}), so its answers and the evaluation do not change. To use the new "
                       "months, the group would replace the file in data/raw/ with the downloaded copy, move "
                       "DATA_END in src/pipeline/config.py, run the pipeline and the tests, and recheck the "
                       "dashboard figures and the query log analysis.")
        if r["revised"]:
            inside = r["revised_in_working_copy"]
            text = (f"**{name}:** iGA revised {r['revised']:,} published values "
                    f"({r['revised_shown_changes']:,} change the number shown at 1 decimal place). ")
            text += (f"{inside:,} of them are inside the working copy (to {end}): check the test-set ground "
                     "truths for those months before updating data/raw/; until then the app keeps the values it "
                     "was evaluated on." if inside else
                     f"None is inside the working copy (to {end}), so no answer or ground truth changes.")
            out.append(text)
        if r["removed_rows"]:
            out.append(f"**{name}:** {r['removed_rows']:,} rows in our copy are no longer published "
                       f"({r['removed_in_working_copy']:,} inside the working copy). Check the dataset page "
                       "for a notice before updating.")
        if r["new_rows_in_existing_months"]:
            out.append(f"**{name}:** {r['new_rows_in_existing_months']:,} new rows in months we already have "
                       "(a new category or household split). The pipeline expects a fixed set of series; "
                       "check it before updating.")
        if r["relabelled"]:
            out.append(f"**{name}:** category names changed in {r['relabelled']:,} rows. The app shows the "
                       "official COICOP names for divisions, so only item names could change on screen.")
        if r["columns_added"] or r["columns_removed"]:
            out.append(f"**{name}:** the columns changed (added: {', '.join(r['columns_added']) or 'none'}; "
                       f"removed: {', '.join(r['columns_removed']) or 'none'}). The pipeline still reads the file.")
        if r["duplicates"]:
            out.append(f"**{name}:** the published file repeats {r['duplicates']:,} rows. The pipeline drops "
                       "identical repeats and stops on conflicting ones.")
    return out


def markdown(report: dict) -> str:
    when = datetime.fromisoformat(report["checked_at"])
    against = ("the files given by hand" if report.get("mode") == "files" else report["portal"])
    lines = [
        "# Data refresh report",
        "",
        f"Checked on {when:%d %B %Y at %H:%M} (Bahrain time) against {against}, by "
        "`python -m scripts.refresh_sources`. The working copy in data/raw/ was not changed.",
        "",
        f"**Result: {report['result']}.**",
        "",
    ]
    ds = report["datasets"]
    head = "| | " + " | ".join(config.SOURCE_NAMES[r["dataset"]] for r in ds) + " |"
    lines += [head, "|---|" + "---|" * len(ds)]

    def row(label, fn):
        cells = []
        for r in ds:
            try:
                cells.append(fn(r) if r["result"] != FAILED else "–")
            except (KeyError, TypeError):
                cells.append("–")
        lines.append(f"| {label} | " + " | ".join(cells) + " |")

    lines.append("| Result | " + " | ".join(r["result"] for r in ds) + " |")
    row("Rows: our copy → published", lambda r: f"{r['our_copy']['rows']:,} → {r['published']['rows']:,}")
    row("Months: our copy → published", lambda r: f"{r['our_copy']['months']} → {r['published']['months']}")
    row("New rows (new months)", lambda r: (f"{r['new_rows']:,} (" + ", ".join(
        f"{_month(m)}: {c}" for m, c in r["new_rows_by_month"].items()) + ")") if r["new_rows_by_month"]
        else _n(r["new_rows"]))
    row(f"Revised values (inside the working copy, to {_month(report['data_end'])})",
        lambda r: f"{r['revised']:,} ({r['revised_in_working_copy']:,})")
    row("Revised values that change the shown number (1 d.p.)", lambda r: _n(r["revised_shown_changes"]))
    row("Rows no longer published", lambda r: _n(r["removed_rows"]))
    row("New rows in months we already have", lambda r: _n(r["new_rows_in_existing_months"]))
    row("Renamed categories (rows)", lambda r: _n(r["relabelled"]))
    row("Columns added / removed", lambda r: _cell((", ".join(r["columns_added"]) or "none") + " / "
                                                   + (", ".join(r["columns_removed"]) or "none")))
    row("Repeated rows in the published file", lambda r: _n(r["duplicates"]))
    row("The pipeline reads the published file", lambda r: "yes" if r.get("pipeline_reads_it") else "no")
    row("Download", lambda r: (f"{r['download_s']} s, " if r.get("download_s") is not None else "")
        + f"{r['bytes'] / 1024:,.0f} KB")
    row("Portal: records / last modified", lambda r: (f"{r['portal'].get('records_count', '–')} / "
                                                      f"{r['portal'].get('modified', '–')}") if r.get("portal")
        else "–")
    lines += ["", "## What to do", ""] + [f"- {a}" for a in advice(report)]

    for r in ds:
        name = config.SOURCE_NAMES[r["dataset"]]
        if r["result"] == FAILED:
            if r.get("attempts"):
                lines += ["", f"## {name}: download attempts", ""] + [f"- {a}" for a in r["attempts"]]
            continue
        lists = r["lists"]
        if lists["revised"]:
            lines += ["", f"## {name}: revised values" + (f" (first {LIST_LIMIT})" if r["revised"] > LIST_LIMIT
                                                           else ""), "",
                      "| month | code | households | category | our copy | published | difference | "
                      "shown number changes | inside the working copy |",
                      "|---|---|---|---|---|---|---|---|---|"]
            for x in lists["revised"]:
                diff = "" if x["difference"] is None else f"{x['difference']:+.6g}"
                lines.append(f"| {_month(x['period'])} | {x['code']} | {x['population']} | {_cell(x['label_new'])} | "
                             f"{x['raw_value_old']} | {x['raw_value_new']} | {diff} | "
                             f"{'yes' if x['shown_changes'] else 'no'} | {'yes' if x['in_working_copy'] else 'no'} |")
        for kind, title in (("removed", "rows no longer published"), ("relabelled", "renamed categories")):
            if lists[kind]:
                total = r["removed_rows"] if kind == "removed" else r["relabelled"]
                lines += ["", f"## {name}: {title}" + (f" (first {LIST_LIMIT})" if total > LIST_LIMIT else ""), ""]
                if kind == "removed":
                    lines += ["| month | code | households | category | value |", "|---|---|---|---|---|"]
                    lines += [f"| {_month(x['period'])} | {x['code']} | {x['population']} | {_cell(x['label'])} | "
                              f"{x['raw_value']} |" for x in lists[kind]]
                else:
                    lines += ["| month | code | households | our copy | published |", "|---|---|---|---|---|"]
                    lines += [f"| {_month(x['period'])} | {x['code']} | {x['population']} | {_cell(x['label_old'])} | "
                              f"{_cell(x['label_new'])} |" for x in lists[kind]]
    lines += ["", "## Sources", ""]
    for r in ds:
        src = config.SOURCES[r["dataset"]]
        how = "Downloaded from" if r.get("download_s") is not None else "Read from the file"
        extra = f" {how} {r['from']}; SHA-256 {r['sha256'][:16]}…" if r.get("sha256") else ""
        lines.append(f"- {config.SOURCE_NAMES[r['dataset']]}: {src['title']} ({src['url']}).{extra}")
    lines += ["", config.ATTRIBUTION, "", f"<!-- refresh-fingerprint: {report.get('fingerprint', '')} -->", ""]
    return "\n".join(lines)


def save(report: dict, out_dir: Path = REPORT_DIR) -> tuple[Path, Path]:
    """Write the report as Markdown and JSON, named by date; a second run on one day replaces the first."""
    out_dir.mkdir(parents=True, exist_ok=True)
    day = datetime.fromisoformat(report["checked_at"]).strftime("%Y-%m-%d")
    md, js = out_dir / f"refresh_{day}.md", out_dir / f"refresh_{day}.json"
    md.write_text(markdown(report), encoding="utf-8")
    js.write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    return md, js
