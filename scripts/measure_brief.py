"""Measure enhancement 3 (one-page brief for managers): does the brief keep the summary report's figures,
findings and citations, and how much shorter is it?

For every case (a selection, with or without an answer), the summary report (F9) and the brief are built from
the same data, then compared:

  figures    every figure the brief shows is compared with the same cell of the report's key-figures table;
  findings   every plain-words finding of the report must appear in the brief, word for word;
  citations  every document passage the report cites for the answer must appear in the brief, and every citation
             the answer itself writes in [brackets] must be in the brief's numbered sources;
  answer     the answer must read word for word as in the report once its numbers are put back as citations;
  length     the words a reader sees, and the A4 pages when each file is printed with Chrome or Edge, the same
             way a user prints it (File > Print > Save as PDF), with the same paper and margins for both.

Cases: 3 households x 4 periods x 3 category choices with no question asked (36), and each of the 32 development
answers of v1 and v2 in the results workbook, once with the dashboard's default 4 categories and once with the
largest table the dashboard allows (9 rows), over the last 12 months for all households (64). The held-out
answers are not used.

    python -m scripts.measure_brief             writes results/brief_measurement.csv and prints the summary
    python -m scripts.measure_brief --no-pages  skips the page count (no browser needed)
"""
from __future__ import annotations

import argparse
import csv
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path

import pandas as pd

from src.dashboard import brief as B
from src.dashboard import report as R
from src.pipeline import analytics as A
from src.pipeline import config
from src.qa.engine import Answer, ToolCall

OUT = config.REPO_ROOT / "results" / "brief_measurement.csv"
WORKBOOK = config.REPO_ROOT / "results" / "IT8413 - Group Project Test Set and Results (G2).xlsx"
HOUSEHOLDS = ["National", "Bahraini", "Non-Bahraini"]
PERIODS = {"Last 12 months": 12, "Last 3 years": 36, "Since April 2019": "base", "All years": "all"}
CHOICES = {"default (4)": ["0", "01", "04", "07"],                     # the dashboard's own default
           "largest (9)": ["0", "01", "02", "03", "04", "05", "06", "07", "08"],   # 8, the maximum, plus All items
           "one (1)": ["01"]}
SAME_PAGE = "@page{size:A4;margin:12mm 14mm}"      # the brief's own print settings, given to both files
FIELDS = ["case", "households", "period", "categories", "answer", "figures_compared", "figures_identical",
          "findings_in_report", "findings_in_brief", "citations_in_report", "citations_in_brief",
          "inline_citations", "inline_citations_in_brief", "answer_unchanged",
          "words_report", "words_brief", "pages_report", "pages_brief"]


# ---------------------------------------------------------------- reading the two files
class _Reader(HTMLParser):
    """Visible text, tables (header and rows), and the text of elements with a given class."""

    def __init__(self, classes=("find", "cite", "src")):
        super().__init__()
        self.text, self.tables, self.by_class = [], [], {c: [] for c in classes}
        self._skip, self._cell, self._row, self._open = 0, None, None, []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("style", "title", "script"):
            self._skip += 1
        if tag == "table":
            self.tables.append([])
        elif tag == "tr" and self.tables:
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []
        cls = a.get("class", "")
        self._open.append((tag, cls if cls in self.by_class else None, len(self.text)))

    def handle_endtag(self, tag):
        if tag in ("style", "title", "script"):
            self._skip -= 1
        if tag in ("td", "th") and self._cell is not None and self._row is not None:
            self._row.append(" ".join("".join(self._cell).split())); self._cell = None
        elif tag == "tr" and self._row is not None and self.tables:
            self.tables[-1].append(self._row); self._row = None
        while self._open:
            t, cls, start = self._open.pop()
            if cls:
                self.by_class[cls].append(" ".join(" ".join(self.text[start:]).split()))
            if t == tag:
                break

    def handle_data(self, data):
        if self._skip:
            return
        self.text.append(data)
        if self._cell is not None:
            self._cell.append(data)


def read(page: str) -> _Reader:
    r = _Reader(); r.feed(page); r.close()
    return r


def words(page: str) -> int:
    return len(" ".join(read(page).text).split())


def figures_table(r: _Reader) -> dict[tuple[str, str], str]:
    """{(category, column): cell} of the table whose first header cell is "Category"."""
    for t in r.tables:
        if t and t[0] and t[0][0] == "Category":
            head = t[0]
            return {(row[0], head[i]): row[i] for row in t[1:] for i in range(1, len(head))}
    return {}


def compare(report: str, brief: str, ans) -> dict:
    rr, bb = read(report), read(brief)
    rep, bri = figures_table(rr), figures_table(bb)
    same = sum(1 for k, v in bri.items() if rep.get(k) == v)
    finds_r = rr.by_class["find"]
    brief_finds = set(bb.by_class["find"])
    cites_r = [" ".join(c.split()) for c in rr.by_class["cite"]]
    brief_text = " ".join(" ".join(bb.text).split())
    row = {"figures_compared": len(bri), "figures_identical": same,
           "findings_in_report": len(finds_r), "findings_in_brief": sum(1 for f in finds_r if f in brief_finds),
           "citations_in_report": len(cites_r), "citations_in_brief": sum(1 for c in cites_r if c in brief_text),
           "inline_citations": "", "inline_citations_in_brief": "", "answer_unchanged": "",
           "words_report": words(report), "words_brief": words(brief)}
    if ans is not None and ans.status != "error":
        text, refs = B.numbered(ans.answer)
        original = B.INLINE_CITATION.sub(lambda m: "[" + " ".join(m.group(1).split()) + "]", ans.answer)
        sources = [" ".join(s.split()) for s in bb.by_class["src"]]
        row.update(inline_citations=len(refs), inline_citations_in_brief=sum(1 for r in refs if r in sources),
                   answer_unchanged=int(B.restore(text, refs) == original))
    return row


# ---------------------------------------------------------------- printing (page count)
def find_browser() -> str | None:
    """Chrome, Chromium or Edge: the PRICELENS_BROWSER variable, the PATH, then the usual install places."""
    if os.environ.get("PRICELENS_BROWSER"):
        return os.environ["PRICELENS_BROWSER"]
    for name in ("google-chrome", "chromium", "chromium-browser", "chrome", "msedge"):
        if shutil.which(name):
            return shutil.which(name)
    places = [Path(os.environ.get(v, "")) / p for v in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")
              for p in (r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe")
              if os.environ.get(v)]
    places.append(Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"))
    return next((str(p) for p in places if p.is_file()), None)


def pages(page: str, browser: str, work: Path, name: str) -> int | None:
    """A4 pages when printed; the report gets the same paper and margins as the brief (in this copy only)."""
    src, pdf = work / f"{name}.html", work / f"{name}.pdf"
    src.write_text(page.replace("</head>", f"<style>{SAME_PAGE}</style></head>", 1), encoding="utf-8")
    pdf.unlink(missing_ok=True)
    cmd = [browser, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
           "--disable-background-networking", "--disable-component-update", f"--user-data-dir={work / 'profile'}",
           "--no-pdf-header-footer", "--print-to-pdf-no-header", f"--print-to-pdf={pdf}", src.resolve().as_uri()]
    if getattr(os, "geteuid", lambda: 1)() == 0:      # Chrome refuses to run as root (Linux servers) without it
        cmd.insert(1, "--no-sandbox")
    try:
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=90, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if not pdf.exists():
        return None
    return len(re.findall(rb"/Type\s*/Page(?![s\w])", pdf.read_bytes())) or None


# ---------------------------------------------------------------- the cases
def period_start(data, population: str, rule) -> pd.Timestamp:
    have = data.cpi[(data.cpi["population"] == population) & data.cpi["index"].notna()]
    months = sorted(pd.to_datetime(have["period"].unique()))
    end = pd.Timestamp(config.DATA_END)
    months = [m for m in months if m <= end]
    if rule == "all":
        return months[0]
    if rule == "base":
        return pd.Timestamp(config.BASE_PERIOD + "-01")
    return months[max(0, len(months) - rule)]


def selections(data) -> list[tuple[str, A.Filters, dict]]:
    out = []
    end = pd.Timestamp(config.DATA_END)
    for pop in HOUSEHOLDS:
        for pname, rule in PERIODS.items():
            for cname, codes in CHOICES.items():
                f = A.Filters(period_start(data, pop, rule), end, codes, pop, "yoy")
                out.append((f"{pop} · {pname} · {cname}", f, {"households": pop, "period": pname,
                                                               "categories": cname, "answer": ""}))
    return out


def development_answers(path: Path = WORKBOOK) -> list[tuple[str, Answer]]:
    """The development answers of v1 and v2 as recorded in the results workbook, as the app stores them."""
    import openpyxl
    rows = list(openpyxl.load_workbook(path, read_only=True, data_only=True)["Results"].iter_rows(values_only=True))
    head = list(rows[0])
    col = {name: head.index(name) for name in ("Run", "QID", "Set", "Question", "Answer (as produced)",
                                               "Citation (as produced)", "Refusal behavior")}
    out = []
    for r in rows[1:]:
        if r[col["Run"]] not in ("v1", "v2") or r[col["Set"]] != "Development":
            continue
        cites = [c.strip() for c in str(r[col["Citation (as produced)"]] or "").split(" | ") if c.strip()]
        docs = [c for c in cites if not c.startswith("Dataset")]
        datasets = [re.sub(r"\s*\([a-z_]+\)$", "", c) for c in cites if c.startswith("Dataset")]
        calls = []
        if datasets:
            calls.append(ToolCall("get_change", {}, {"status": "ok", "sources": ", ".join(datasets)}))
        if docs:
            calls.append(ToolCall(R.SEARCH_TOOL, {}, {"status": "ok", "passages": [
                {"id": c, "citation": c, "language": "en", "text": "", "status": ""} for c in docs]}))
        refusal = str(r[col["Refusal behavior"]] or "")
        status = "declined" if refusal.startswith(("Declined", "Correct refusal")) else "answered"
        out.append((f"{r[col['Run']]} {r[col['QID']]}",
                    Answer(question=str(r[col["Question"]] or ""), answer=str(r[col["Answer (as produced)"]] or ""),
                           status=status, tool_calls=calls)))
    return out


def run(data, count_pages: bool = True, out: Path = OUT, answers=None, quiet: bool = False) -> list[dict]:
    say = (lambda *a, **k: None) if quiet else print
    browser = find_browser() if count_pages else None
    if count_pages and not browser:
        say("No Chrome or Edge found: the page count is left empty (set PRICELENS_BROWSER to the browser's path).")
    start, end = period_start(data, "National", 12), pd.Timestamp(config.DATA_END)
    answers = development_answers() if answers is None else answers
    cases = [(name, f, info, None) for name, f, info in selections(data)]
    for cname in ("default (4)", "largest (9)"):
        f = A.Filters(start, end, CHOICES[cname], "National", "yoy")
        cases += [(f"answer {qid} · {cname}", f, {"households": "National", "period": "Last 12 months",
                                                  "categories": cname, "answer": qid}, ans) for qid, ans in answers]
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for i, (name, f, info, ans) in enumerate(cases, 1):
            report = R.build(data, f, answer=ans)
            brief = B.build(data, f, answer=ans)
            row = {"case": name, **info, **compare(report, brief, ans)}
            row["pages_report"] = pages(report, browser, work, "report") if browser else None
            row["pages_brief"] = pages(brief, browser, work, "brief") if browser else None
            rows.append(row)
            say(f"  {i:>2}/{len(cases)} {name}: brief {row['words_brief']} words"
                + (f", {row['pages_brief']} page(s); report {row['pages_report']}" if browser else ""))
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS); w.writeheader(); w.writerows(rows)
    return rows


def summary(rows: list[dict]) -> str:
    tot = lambda k: sum(int(r[k] or 0) for r in rows)
    med = lambda k: statistics.median(int(r[k]) for r in rows)
    lines = [f"Cases: {len(rows)} ({sum(1 for r in rows if not r['answer'])} selections, "
             f"{sum(1 for r in rows if r['answer'])} with a development answer)",
             f"Figures identical to the report: {tot('figures_identical')} of {tot('figures_compared')}",
             f"Findings kept: {tot('findings_in_brief')} of {tot('findings_in_report')}",
             f"Document passages kept: {tot('citations_in_brief')} of {tot('citations_in_report')}",
             f"Citations written in the answers kept as numbered sources: {tot('inline_citations_in_brief')} of "
             f"{tot('inline_citations')}",
             f"Answers word for word as in the report: {tot('answer_unchanged')} of "
             f"{sum(1 for r in rows if r['answer_unchanged'] not in ('', None))}",
             f"Words: report median {med('words_report'):.0f}, brief median {med('words_brief'):.0f} "
             f"(max {max(int(r['words_brief']) for r in rows)})"]
    printed = [r for r in rows if r["pages_brief"] not in (None, "")]
    if printed:
        rep = [int(r["pages_report"]) for r in printed]
        lines.append(f"A4 pages: report median {statistics.median(rep):.0f} (range {min(rep)}-{max(rep)}); "
                     f"brief on one page in {sum(1 for r in printed if int(r['pages_brief']) == 1)} of {len(printed)}")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--no-pages", action="store_true", help="skip printing (no browser needed)")
    args = ap.parse_args(argv)
    from src.pipeline.run import build
    rows = run(build(), count_pages=not args.no_pages)
    print("\n" + summary(rows) + f"\n\nWritten: {OUT.relative_to(config.REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
