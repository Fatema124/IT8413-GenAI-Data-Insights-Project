"""Enhancement 3: a one-page brief for managers (brief Section 10: export of the report for a named audience).

The summary report (F9, src/dashboard/report.py) is the full record of a selection: every figure, two charts, the
cited passages in full, the data notes, the model settings and the limits of use. It is written for the person who
checks the work. A manager, or the Minister's office the department answers, needs the result on one page: the
headline, the key figures, the answer to the question asked and where each part comes from.

This brief is that page. It takes every figure, finding and citation from the report's own functions
(report.summary_frame, report.findings, report.passages), so the two always agree, and it adds nothing of its own:
no new calculation and no model call. It leaves out what a manager does not read on the page (index levels, the
charts, the tool steps, the passage text, the settings), and points to the report for them. The passage text is
also left out because the brief is the page most likely to be sent on, and the publishers' terms do not allow
republishing it: the brief cites the article and the report quotes it.

Like the report: one HTML file, no internet needed, one A4 page, printed to PDF from the browser.

    from src.dashboard import brief as B
    st.download_button("Download the one-page brief", B.build(data, f, answer=last).encode("utf-8"),
                       B.file_name(f), "text/html")
"""
from __future__ import annotations

import re
from datetime import datetime

import pandas as pd

from src.dashboard import report as R
from src.pipeline import analytics as A
from src.pipeline import config

AUDIENCE = "managers"
# The report's columns a manager reads; "Price level" (an index number) and the base-period change stay in the report.
COLUMNS = ["vs previous month (%)", "vs a year earlier (%)", "Over your period (%)"]


def file_name(f: A.Filters) -> str:
    return f"PriceLens_brief_{pd.Timestamp(f.end):%Y-%m}_{f.population.lower()}.html"


def figures(data, f: A.Filters) -> pd.DataFrame:
    """The report's key figures (the same values), with the columns a manager reads.

    "Period from" is kept only when a category's figures start later than the period chosen, so a change
    over a shorter span is never read as a change over the whole period."""
    full = R.summary_frame(data, f)
    if full.empty:
        return full
    keep = ["Category", *COLUMNS]
    if (full["Period from"] != f"{pd.Timestamp(f.start):%b %Y}").any():
        keep.append("Period from")
    if "Note" in full.columns:
        keep.append("Note")
    return full[keep]


def data_sources(ans) -> list[str]:
    """The datasets the answer's figures came from, each once, in the order the tools used them."""
    out = []
    for call in getattr(ans, "tool_calls", []) or []:
        if call.name == R.SEARCH_TOOL or call.result.get("status") != "ok":
            continue
        for s in [*str(call.result.get("sources", "")).split(","), str(call.result.get("source", ""))]:
            s = s.strip()
            if s and s not in out:
                out.append(s)
    return out


def cited(ans) -> list[str]:
    """Every document passage the answer used, as its citation (with the 2026 amendment status), each once."""
    out = []
    for p in R.passages(ans):
        status = R.DOC_STATUS.get(p.get("status", ""))
        label = p.get("citation", "") + (f" · {status}" if status else "")
        if label and label not in out:
            out.append(label)
    return out


# A citation the model wrote in the answer: square brackets holding a number (an article, a page, a month), as
# the prompt asks for them: [Law 35/2012 (EN), Article 7 (p. 5)] or [Dataset 1, code 04.5, 2026-08].
INLINE_CITATION = re.compile(r"\[([^\[\]\n]*\d[^\[\]\n]*)\]")


def numbered(text: str) -> tuple[str, list[str]]:
    """The answer with each inline citation replaced by its number, and the citations in order, each once.

    Only the citations move: every other word of the answer stays as it was, and every citation keeps its full
    text in the numbered list, so `restore(*numbered(text)) == text` (with spaces inside brackets tidied).
    The same source cited five times becomes one entry, which is what keeps a long answer on one page."""
    refs: list[str] = []

    def number(m):
        key = " ".join(m.group(1).split())
        if key not in refs:
            refs.append(key)
        return f"[{refs.index(key) + 1}]"

    return INLINE_CITATION.sub(number, text), refs


def restore(text: str, refs: list[str]) -> str:
    """The answer as the app showed it, from the brief's numbered form (used to check nothing else changed)."""
    return re.sub(r"\[(\d+)\]", lambda m: f"[{refs[int(m.group(1)) - 1]}]", text)


# Figures and findings per selection. The app builds the brief on every page refresh, and most refreshes (a new
# tab, a question asked) keep the same filters, so this keeps the brief from slowing the page down.
_KEPT: dict = {}


def _parts(data, f: A.Filters) -> tuple[pd.DataFrame, list]:
    key = (len(data.cpi), round(float(data.cpi["index"].sum()), 6), data.weights is not None,   # the same data
           pd.Timestamp(f.start), pd.Timestamp(f.end), tuple(f.codes), f.population, f.measure)
    if key not in _KEPT:
        if len(_KEPT) >= 64:
            _KEPT.clear()
        _KEPT[key] = (figures(data, f), R.findings(data, f))
    return _KEPT[key]


def _figures_html(figs: pd.DataFrame) -> str:
    if figs.empty:
        return "<p class='muted'>No figures for this selection.</p>"
    head = "".join(f"<th>{R.esc(c)}</th>" for c in figs.columns)
    body = ""
    for _, r in figs.iterrows():
        cells = []
        for c in figs.columns:
            v = r[c]
            if c.endswith("(%)"):           # written exactly as the report writes it
                cells.append(f"<td class='n'>{'–' if pd.isna(v) else f'{v:+.1f}%'}</td>")
            else:
                cells.append(f"<td>{R.esc(v)}</td>")
        body += "<tr>" + "".join(cells) + "</tr>"
    return f"<table class='figs'><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def _answer_html(ans) -> str:
    if ans is None:
        return ""
    if ans.status == "error":
        return ("<section><h2>The question asked</h2><p class='muted'>The last question could not be answered, "
                "so it is not in this brief.</p></section>")
    text, refs = numbered(ans.answer)
    body = re.sub(r"\[(\d+)\]", r"<sup class='ref'>[\1]</sup>", R.md(text))
    out = [f"<p class='q'><b>Question.</b> {R.esc(ans.question)}</p>", f"<div class='ans'>{body}</div>"]
    if ans.status == "declined":
        out.append("<p class='muted'>The app declined because the sources do not hold this answer.</p>")
    elif ans.unsupported_numbers:                 # the app's own warning, word for word
        out.append("<p class='warn'>Check this answer: these numbers were not produced by the app's calculations: "
                   f"{R.esc(', '.join(ans.unsupported_numbers))}. Do not quote them without checking.</p>")
    elif ans.tool_calls:                          # the number check passed (src/qa/numbers.py)
        out.append("<p class='ok'>✓ Checked: every number in this answer was found in the figures or passages "
                   "the app looked up.</p>")
    if refs:
        out.append("<p class='src-h'>Sources</p><ol class='srcs'>"
                   + "".join(f"<li class='src'>{R.esc(r)}</li>" for r in refs) + "</ol>")
    docs, datasets = cited(ans), data_sources(ans)
    if docs:                                       # as the report lists them; the report also quotes them
        out.append(f"<p class='psg'><b>Document passages cited ({len(docs)}):</b> "
                   + "; ".join(f"<span>{R.esc(d)}</span>" for d in docs) + ".</p>")
    if datasets:
        out.append(f"<p class='psg'><b>Data:</b> {R.esc(', '.join(datasets))}.</p>")
    return "<section><h2>The question asked</h2>" + "".join(out) + "</section>"


CSS = """
@page{size:A4;margin:9mm 12mm}
body{font-family:system-ui,-apple-system,"Segoe UI",Arial,sans-serif;color:#1b2433;margin:0;background:#f4f6f9;
 font-size:10pt;line-height:1.3}
.page{max-width:780px;margin:20px auto;background:#fff;border:1px solid #dde3ec;border-radius:10px;padding:0 0 8px}
header{background:linear-gradient(120deg,#13264a,#1f4f8f);color:#fff;padding:7px 18px 6px;border-radius:10px 10px 0 0;
 border-bottom:3px solid #c9a227}
header .k{font-size:7pt;letter-spacing:.14em;font-weight:700;color:#a9c6ee;margin:0}
header h1{margin:0 0 1px;font-size:14pt;line-height:1.2} header p{margin:0;color:#d9e2ef;font-size:8.5pt}
section{padding:0 18px} h2{font-size:10.5pt;color:#13264a;border-left:3px solid #1f5fae;padding-left:7px;margin:8px 0 4px}
p{margin:2px 0} .find{margin:1px 0}
table{border-collapse:collapse;width:100%;font-size:9pt;line-height:1.2;margin:2px 0}
th,td{border-bottom:1px solid #e6e9ef;padding:1.5px 5px;text-align:left;vertical-align:top}
th{background:#f3f6fa;color:#3b4456;font-weight:650} td.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.figs th:first-child{width:52%}
.q{background:#f3f7fc;border-left:3px solid #1f5fae;padding:4px 8px;margin:2px 0 3px}
.ans p{margin:2px 0} .ans ul{margin:1px 0;padding-left:17px} .ans li{margin:0}
.ok{color:#1d6b3a;font-size:8.5pt} .warn{color:#7a4a00;background:#fdf8ec;border-left:3px solid #b7860b;padding:3px 8px}
.muted{color:#5b6475;font-size:8.5pt} .src-h{font-weight:650;color:#13264a;margin:4px 0 0;font-size:9pt}
ol.srcs{margin:0;padding-left:20px;font-size:8.5pt} ol.srcs li{margin:0}
sup.ref{font-size:7pt;color:#1f5fae;font-weight:650;vertical-align:super;line-height:0}
.psg{font-size:8pt;line-height:1.25;color:#3b4456;margin:2px 0 0}
footer{margin:8px 18px 0;padding-top:5px;border-top:1px solid #e6e9ef;color:#5b6475;font-size:7pt;line-height:1.3;
 columns:2;column-gap:18px} footer p{margin:0 0 2px} footer b{color:#3b4456}
@media print{body{background:#fff}.page{border:none;margin:0;max-width:none;border-radius:0}
 header{border-radius:0;-webkit-print-color-adjust:exact;print-color-adjust:exact}}
"""


def build(data, f: A.Filters, answer=None, now: datetime | None = None) -> str:
    """The one-page brief as one HTML page (a string)."""
    now = now or datetime.now(R.BAHRAIN)
    period = f"{pd.Timestamp(f.start):%b %Y} – {pd.Timestamp(f.end):%b %Y}"
    who = R.HOUSEHOLDS[f.population]
    figs, found = _parts(data, f)
    badge = {"overall": "●", "up": "▲", "down": "▼", "driver": "◆"}
    finds = "".join(f"<p class='find'>{badge.get(k, '●')} {R.inline(t)}</p>"
                    for k, t in found) or "<p class='muted'>No findings for this selection.</p>"
    uses_docs = answer is not None and answer.status != "error" and bool(cited(answer))
    checks = ["<b>Before quoting a figure in a public reply</b>, check it against the iGA source below."]
    if uses_docs:
        checks.append("<b>Not legal advice:</b> for a dispute, a complaint or a penalty, check the cited article in "
                      "the official Arabic text.")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>PriceLens BH · Brief for {AUDIENCE} · {R.esc(who)} · {R.esc(period)}</title>
<style>{CSS}</style></head>
<body><div class="page">
<header><p class="k">BAHRAIN COST-OF-LIVING MONITOR · ONE-PAGE BRIEF</p><h1>PriceLens BH · Brief for {AUDIENCE}</h1>
<p>{R.esc(who)} · {R.esc(period)} · prices to {pd.Timestamp(config.DATA_END):%b %Y} · generated {now:%d/%m/%Y %H:%M} Bahrain time</p></header>
<section><h2>The headline</h2>{finds}</section>
<section><h2>Key figures · {pd.Timestamp(f.end):%B %Y}</h2>{_figures_html(figs)}</section>
{_answer_html(answer)}
<footer><p>{' '.join(checks)} The full summary report from PriceLens BH has every figure, the charts, the quoted
passages and the settings.</p>
<p>{R.esc(config.OWN_ANALYSIS_NOTE)} Dataset 1 and Dataset 2 are iGA's monthly CPI tables on data.gov.bh; Dataset 3
is iGA's CPI release tables (October 2023).</p>
<p>{R.esc(config.ATTRIBUTION)}</p>
<p>PriceLens BH · IT8413 Group G2 · https://pricelens-bh.streamlit.app</p></footer>
</div></body></html>
"""
