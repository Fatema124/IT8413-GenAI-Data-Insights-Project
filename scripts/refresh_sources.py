"""Enhancement 2: check data.gov.bh for new or revised CPI data (brief Section 10, item 7).

    python -m scripts.refresh_sources                      # download Datasets 1-2, compare, write the report
    python -m scripts.refresh_sources --file D1=path.csv   # compare a file you already have (repeatable)
    python -m scripts.refresh_sources --no-save            # do not keep the downloaded copies
    python -m scripts.refresh_sources --github             # in GitHub Actions (.github/workflows/refresh-sources.yml)

The report is written to results/refresh/refresh_<date>.md and .json; the downloaded copies to
data/refresh/ (not committed). data/raw/ and the prepared data are never changed: the working copy is fixed
so every answer stays reproducible (src/pipeline/refresh.py explains the comparison rules).

Exit code 0 when the check was completed (whatever it found), 1 when a dataset could not be downloaded
or read, so a scheduled run that cannot reach the portal is shown as failed.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from src.pipeline import config
from src.pipeline import refresh as R


def _files(pairs: list[str]) -> dict[str, Path]:
    out = {}
    for pair in pairs:
        source, _, path = pair.partition("=")
        if source not in R.DATASET_IDS or not path:
            raise SystemExit(f"--file expects D1=path or D2=path, not {pair!r}")
        out[source] = Path(path)
    return out


def _github(report: dict, md: Path) -> None:
    """Job summary, step outputs and the issue text for the workflow."""
    summary, output = os.environ.get("GITHUB_STEP_SUMMARY"), os.environ.get("GITHUB_OUTPUT")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write(md.read_text(encoding="utf-8") + "\n")
    if output:
        changed = any(r["result"] in (R.NEW_DATA, R.ATTENTION) for r in report["datasets"])
        with open(output, "a", encoding="utf-8") as fh:
            fh.write(f"result={report['result']}\nchanged={'true' if changed else 'false'}\n"
                     f"report={md.as_posix()}\nfingerprint={report['fingerprint']}\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", action="append", default=[], metavar="D1=PATH",
                    help="compare this file instead of downloading (D1 or D2)")
    ap.add_argument("--no-save", action="store_true", help="do not keep the downloaded copies in data/refresh/")
    ap.add_argument("--github", action="store_true", help="write the GitHub Actions summary and outputs")
    ap.add_argument("--out", type=Path, default=R.REPORT_DIR, help="folder for the report (default results/refresh)")
    args = ap.parse_args(argv)

    files = _files(args.file)
    sources = tuple(files) if files else ("D1", "D2")
    print(f"Checking {', '.join(config.SOURCE_NAMES[s] for s in sources)} against "
          f"{'the given files' if files else R.PORTAL} ...")
    report = R.run(sources, files=files or None, save_dir=None if args.no_save else R.DOWNLOAD_DIR)
    md, js = R.save(report, args.out)

    for r in report["datasets"]:
        name = config.SOURCE_NAMES[r["dataset"]]
        if r["result"] == R.FAILED:
            print(f"  {name}: FAILED - {r['error']}")
            continue
        took = f", downloaded in {r['download_s']} s" if r.get("download_s") is not None else ""
        print(f"  {name}: {r['result']} - {r['published']['rows']:,} rows ({r['published']['months']}){took}; "
              f"new {r['new_rows']:,}, revised {r['revised']:,} ({r['revised_in_working_copy']:,} inside the "
              f"working copy), no longer published {r['removed_rows']:,}, renamed {r['relabelled']:,}")
    print(f"Result: {report['result']} (checked in {report['seconds']} s)")
    print(f"Report: {md.relative_to(config.REPO_ROOT) if md.is_relative_to(config.REPO_ROOT) else md}")
    for line in R.advice(report):
        print("  - " + line.replace("**", ""))
    if args.github:
        _github(report, md)
    return 1 if any(r["result"] == R.FAILED for r in report["datasets"]) else 0


if __name__ == "__main__":
    sys.exit(main())
