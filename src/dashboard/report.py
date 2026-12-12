"""Summary report (F9): one downloadable file for what the user is looking at.

The brief: "a downloadable summary report for the current selection, containing computed
figures, at least one visualization, and cited document passages."

    from src.dashboard import report as R
    html = R.build(data, f, by_nat, answer=last_answer, colours=colours)
    st.download_button("Download the summary report", html.encode("utf-8"), R.file_name(f), "text/html")

The report is a single HTML file: it opens in any browser with no internet, keeps Arabic
passages right to left, and prints to PDF from the browser (File > Print > Save as PDF).
It holds:

  1. the selection (households, period, categories, measure);
  2. the key figures for every selected category (the same table as the dashboard and its CSV);
  3. "In plain words": the same computed findings as the dashboard;
  4. two charts drawn here as SVG: change over time, and the comparison between categories;
  5. the last question asked, its answer, the figures each tool returned, and the document
     passages it cited, with their citations;
  6. data notes, the model and settings that produced the answer, the sources and the limits of use.

Everything comes from the same functions the dashboard uses (chart_data, explain), so the
report and the screen always agree. Nothing here needs Streamlit, so it is tested on its own.
"""
from __future__ import annotations

import html
import math
import re
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pandas as pd

from src.dashboard import chart_data as cd
from src.dashboard import explain as E
from src.pipeline import analytics as A
from src.pipeline import config

BAHRAIN = timezone(timedelta(hours=3), "Bahrain")     # no daylight saving; no tz database needed on Windows
HOUSEHOLDS = {"National": "All households (national)", "Bahraini": "Bahraini households",
              "Non-Bahraini": "Non-Bahraini households"}
POP_COLOURS = {"National": "#2a78d6", "Bahraini": "#eb6834", "Non-Bahraini": "#1baf7a"}
INK, MUTED, GRID, AXIS = "#1b2433", "#5b6475", "#e6e9ef", "#c5ccd6"
SEARCH_TOOL = "search_documents"
DOC_STATUS = {                                         # as src/documents/display.py shows them
    "superseded": "replaced by Law No. 28 of 2026",
    "amended": "changed by Law No. 28 of 2026",
    "amending": "Law No. 28 of 2026: text in force",
    "guidance": "Ministry guidance (2016)",
    "statistics": "iGA release (September 2023)",
}


def esc(x) -> str:
    return html.escape("" if x is None else str(x))


def md(text: str) -> str:
    """The small part of Markdown the app's text uses: **bold**, bullet lines, line breaks."""
    out, items = [], []
    for line in esc(text).splitlines():
        line = re.sub(r"[*][*](.+?)[*][*]", r"<b>\1</b>", line)
        bullet = re.match(r"^\s*(?:[-*•]|\d+[.)])\s+(.*)", line)
        if bullet:
            items.append(f"<li>{bullet.group(1)}</li>")
            continue
        if items:
            out.append("<ul>" + "".join(items) + "</ul>"); items = []
        if line.strip():
            out.append(f"<p>{line}</p>")
    if items:
        out.append("<ul>" + "".join(items) + "</ul>")
    return "".join(out)


def inline(text: str) -> str:
    """One line of app text: escaped, with **bold** kept."""
    return re.sub(r"[*][*](.+?)[*][*]", r"<b>\1</b>", esc(text))


def file_name(f: A.Filters) -> str:
    return f"PriceLens_report_{pd.Timestamp(f.end):%Y-%m}_{f.population.lower()}.html"


# --------------------------------------------------------------------------
# Figures (shared with the dashboard's "Your categories in numbers" table)
# --------------------------------------------------------------------------
def summary_frame(data, f: A.Filters) -> pd.DataFrame:
    """Key figures for every selected category: the dashboard table, its CSV and this report."""
    summary = cd.selection_summary(data.cpi, f)
    if summary.empty:
        return pd.DataFrame()
    marked = cd.summary_flagged_codes(data.discrepancies, f, summary)
    show = pd.DataFrame({
        "Category": summary["code"] + "  " + summary["name"].map(E.display_name),
        "Price level": summary["index"],
        "vs previous month (%)": summary["mom"],
        "vs a year earlier (%)": summary["yoy"],
        "vs April 2019 (%)": summary["base"],
        "Over your period (%)": summary["over_range"],
        "Period from": summary["range_start"].map(lambda p: pd.Timestamp(p).strftime("%b %Y") if p else "–"),
        "Note": summary["code"].map(lambda c: "⚠ uses 2022 values that differ from iGA's table"
                                    if c in marked else ""),
    })
    if not show["Note"].any():
        show = show.drop(columns=["Note"])
    return show


def findings(data, f: A.Filters) -> list[tuple[str, str]]:
    f = replace(f, measure="yoy")      # as the dashboard's "In plain words": always the yearly change
    return E.key_findings_tagged(data.cpi, data.weights, f,
                                 cd.end_month_flagged_codes(data.discrepancies, f, f.measure))


# --------------------------------------------------------------------------
# Charts, drawn as SVG so the file needs nothing else to show them
# --------------------------------------------------------------------------
def _nice_ticks(lo: float, hi: float, n: int = 5) -> list[float]:
    span = (hi - lo) or 1.0
    raw = span / n
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    first = math.ceil(lo / step) * step
    return [round(first + i * step, 6) for i in range(int((hi - first) / step) + 1)]


def _fmt(v: float, measure: str) -> str:
    return f"{v:.1f}" if measure == "index" else f"{v:+.1f}%"


def line_chart(df: pd.DataFrame, f: A.Filters, colours: dict[str, str], width: int = 760, height: int = 300) -> str:
    """Change over time: one line per category; gaps in the data stay gaps."""
    df = df.dropna(subset=["value"])
    if df.empty:
        return ""
    left, right, top, bottom = 52, 16, 14, 34
    ref = 100.0 if f.measure == "index" else 0.0
    lo, hi = min(df["value"].min(), ref), max(df["value"].max(), ref)
    pad = (hi - lo) * 0.08 or 1.0
    lo, hi = lo - pad, hi + pad
    t0, t1 = df["period"].min(), df["period"].max()
    months = max((t1.year - t0.year) * 12 + t1.month - t0.month, 1)
    X = lambda p: left + (width - left - right) * ((p.year - t0.year) * 12 + p.month - t0.month) / months
    Y = lambda v: top + (height - top - bottom) * (hi - v) / (hi - lo)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" class="chart" role="img" '
             f'aria-label="Line chart of {esc(E.MEASURES[f.measure]["label"])}">']
    for t in _nice_ticks(lo, hi):
        parts.append(f'<line x1="{left}" x2="{width - right}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" stroke="{GRID}"/>'
                     f'<text x="{left - 6}" y="{Y(t) + 4:.1f}" text-anchor="end" class="ax">{t:g}</text>')
    parts.append(f'<line x1="{left}" x2="{width - right}" y1="{Y(ref):.1f}" y2="{Y(ref):.1f}" stroke="{MUTED}" '
                 f'stroke-dasharray="4 4"/>')
    for p in cd.month_ticks(t0, t1):
        fmt = "%Y" if months > 48 else "%b %Y"
        parts.append(f'<text x="{X(p):.1f}" y="{height - 12}" text-anchor="middle" class="ax">{p.strftime(fmt)}</text>')
    for code, g in df.sort_values("period").groupby("code", sort=False):
        full = pd.date_range(g["period"].min(), g["period"].max(), freq="MS")
        s = g.set_index("period")["value"].reindex(full)
        path, pen = [], "M"
        for p, v in s.items():
            if pd.isna(v):
                pen = "M"; continue
            path.append(f"{pen}{X(p):.1f},{Y(v):.1f}"); pen = "L"
        parts.append(f'<path d="{" ".join(path)}" fill="none" stroke="{colours.get(code, INK)}" stroke-width="2" '
                     f'stroke-linejoin="round" stroke-linecap="round"/>')
    parts.append("</svg>")
    return "".join(parts)


def bar_chart(df: pd.DataFrame, f: A.Filters, colours: dict[str, str], by_nat: bool, width: int = 760) -> str:
    """Comparison at the end month: one bar per category (per household group when comparing groups)."""
    df = df.dropna(subset=["value"])
    if df.empty:
        return ""
    label_w, right, row = 270, 70, 26
    order = df.groupby("code")["value"].max().sort_values(ascending=False).index.tolist()
    groups = [g for g in ("National", "Bahraini", "Non-Bahraini") if g in set(df["group"])] if by_nat else [None]
    rows = [(c, g) for c in order for g in groups]
    rows = [(c, g) for c, g in rows if len(df[(df["code"] == c) & ((df["group"] == g) if g else True)])]
    height = 16 + row * len(rows)
    lo, hi = min(0.0, df["value"].min()), max(0.0, df["value"].max())
    span = (hi - lo) or 1.0
    X = lambda v: label_w + (width - label_w - right) * (v - lo) / span
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" class="chart" role="img" '
             f'aria-label="Bar chart comparing categories">']
    for i, (code, g) in enumerate(rows):
        r = df[(df["code"] == code) & ((df["group"] == g) if g else True)].iloc[0]
        y = 8 + i * row
        colour = POP_COLOURS.get(g, "#2a78d6") if by_nat else colours.get(code, "#2a78d6")
        group = {"National": " · All", "Bahraini": " · Bahraini", "Non-Bahraini": " · Non-Bahraini"}.get(g, "")
        name = f"{code} {E.display_name(r['name'])}"
        room = 44 - len(group)                         # shorten the category name, never the household group
        name = (name if len(name) <= room else name[:room - 1] + "…") + group
        x0, x1 = sorted((X(0), X(r["value"])))
        parts.append(f'<text x="{label_w - 8}" y="{y + 14}" text-anchor="end" class="lb">{esc(name)}</text>'
                     f'<rect x="{x0:.1f}" y="{y + 3}" width="{max(x1 - x0, 1):.1f}" height="{row - 9}" rx="3" '
                     f'fill="{colour}"/>'
                     f'<text x="{x1 + 5:.1f}" y="{y + 14}" class="vl">{esc(_fmt(r["value"], f.measure))}</text>')
    parts.append(f'<line x1="{X(0):.1f}" x2="{X(0):.1f}" y1="4" y2="{height - 4}" stroke="{AXIS}"/></svg>')
    return "".join(parts)


def legend(codes: list[str], names: dict[str, str], colours: dict[str, str]) -> str:
    items = "".join(f'<span class="key"><i style="background:{colours.get(c, INK)}"></i>'
                    f'{esc(c)} {esc(E.display_name(names.get(c, c)))}</span>' for c in codes)
    return f'<div class="legend">{items}</div>'


# --------------------------------------------------------------------------
# The answer and its sources
# --------------------------------------------------------------------------
def passages(ans) -> list[dict]:
    """The passages search_documents returned for this answer, in order, each once."""
    seen, out = set(), []
    for call in getattr(ans, "tool_calls", []) or []:
        if call.name == SEARCH_TOOL and call.result.get("status") == "ok":
            for p in call.result.get("passages", []):
                if p.get("id") not in seen:
                    seen.add(p.get("id")); out.append(p)
    return out


def _answer_section(ans) -> str:
    if ans is None:
        return ("<p class='muted'>No question has been asked in this session yet. Ask one in the "
                "<b>Ask a question</b> tab, then download the report again to include the answer and the "
                "document passages it cites.</p>")
    out = [f"<p class='q'><b>Question.</b> {esc(ans.question)}</p>"]
    if ans.status == "error":
        out.append(f"<p class='warn'>The model could not answer: {esc(ans.answer)}</p>")
        return "".join(out)
    out.append(f"<div class='ans'>{md(ans.answer)}</div>")
    if ans.status == "declined":
        out.append("<p class='muted'>The app declined because the sources do not hold this answer.</p>")
    if ans.unsupported_numbers:
        out.append("<p class='warn'>Check this answer: these numbers were not produced by the app's "
                   f"calculations: {esc(', '.join(ans.unsupported_numbers))}.</p>")
    steps = [c for c in ans.tool_calls if c.name != SEARCH_TOOL]
    if steps:
        body = "".join(
            f"<tr><td>{i}</td><td>{esc(c.name)}</td><td>{esc(c.result.get('name', ''))} "
            f"{esc(c.result.get('population', ''))} {esc(c.result.get('period', ''))}</td>"
            f"<td><b>{esc(c.result.get('display', c.result.get('status', '')))}</b></td></tr>"
            for i, c in enumerate(steps, 1))
        out.append("<h3>How the figures were worked out</h3><table><thead><tr><th>#</th><th>Tool</th>"
                   f"<th>For</th><th>Result</th></tr></thead><tbody>{body}</tbody></table>")
    ps = passages(ans)
    out.append(f"<h3>Document passages cited ({len(ps)})</h3>")
    if not ps:
        out.append("<p class='muted'>This answer did not use the documents.</p>")
    for p in ps:
        status = DOC_STATUS.get(p.get("status", ""))
        rtl = p.get("language") == "ar"
        out.append(f"<div class='psg'><p class='cite'><b>{esc(p.get('citation', ''))}</b>"
                   + (f" · <i>{esc(status)}</i>" if status else "") + "</p>"
                   + (f"<p class='muted'>{esc(p['note'])}</p>" if p.get("note") else "")
                   + f"<div class='txt' dir='{'rtl' if rtl else 'ltr'}' lang='{'ar' if rtl else 'en'}'>"
                   f"{esc(p.get('text', ''))}</div></div>")
    if ps:
        out.append("<p class='muted'>Passages are quoted so the answer can be checked. The publishers' terms "
                   "(MOIC, iGA) do not allow republishing them.</p>")
    t = ans.tokens or {}
    try:
        asked = datetime.fromisoformat(ans.asked_at).astimezone(BAHRAIN).strftime("%d/%m/%Y %H:%M (Bahrain time)")
    except (TypeError, ValueError):
        asked = ans.asked_at
    out.append(f"<p class='muted'>Answered {esc(asked)} in {ans.latency_s:.1f} s · "
               f"{t.get('total', 0):,} tokens · settings {esc(ans.settings.get('version', ''))}</p>")
    return "".join(out)


def _settings_table(ans, settings_rows: list[dict] | None) -> str:
    if ans is not None and ans.settings:
        body = "".join(f"<tr><td>{esc(k)}</td><td>{esc(v)}</td></tr>" for k, v in ans.settings.items())
        return ("<p>The exact settings stored with the answer above:</p>"
                f"<table><thead><tr><th>Setting</th><th>Value</th></tr></thead><tbody>{body}</tbody></table>")
    if settings_rows:
        body = "".join(f"<tr><td>{esc(r['Setting'])}</td><td>{esc(r['Value'])}</td></tr>" for r in settings_rows)
        return f"<table><thead><tr><th>Setting</th><th>Value</th></tr></thead><tbody>{body}</tbody></table>"
    return ""


# --------------------------------------------------------------------------
# The report
# --------------------------------------------------------------------------
CSS = """
body{font-family:system-ui,-apple-system,"Segoe UI",Arial,sans-serif;color:#1b2433;margin:0;background:#f4f6f9}
.page{max-width:900px;margin:24px auto;background:#fff;padding:0 0 28px;border:1px solid #dde3ec;border-radius:10px}
header{background:linear-gradient(120deg,#13264a,#1f4f8f);color:#fff;padding:22px 32px 18px;border-radius:10px 10px 0 0;
 border-bottom:4px solid #c9a227}
header .k{font-size:11px;letter-spacing:.14em;font-weight:700;color:#a9c6ee;margin:0}
header h1{margin:4px 0 6px;font-size:26px} header p{margin:0;color:#d9e2ef;font-size:13px}
section{padding:6px 32px} section p{font-size:13.5px} h2{font-size:17px;color:#13264a;border-left:4px solid #1f5fae;padding-left:8px;margin:22px 0 8px}
h3{font-size:14px;color:#13264a;margin:14px 0 6px}
table{border-collapse:collapse;width:100%;font-size:12.5px;margin:6px 0}
th,td{border-bottom:1px solid #e6e9ef;padding:5px 7px;text-align:left;vertical-align:top}
th{background:#f3f6fa;color:#3b4456;font-weight:650} td.n{text-align:right;font-variant-numeric:tabular-nums}
.sel td:first-child{color:#5b6475;width:150px}
.find{margin:4px 0;font-size:13.5px} .muted{color:#5b6475;font-size:12.5px} .warn{color:#7a4a00;background:#fdf8ec;
 border-left:4px solid #b7860b;padding:6px 10px;font-size:13px}
.chart{width:100%;height:auto;display:block} .ax{font-size:11px;fill:#5b6475} .lb{font-size:11.5px;fill:#1b2433}
.vl{font-size:11px;fill:#3b4456;font-weight:600}
.legend{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:12px;margin:4px 0 8px}
.key i{display:inline-block;width:14px;height:3px;margin-right:6px;vertical-align:middle;border-radius:2px}
.q{background:#f3f7fc;border-left:4px solid #1f5fae;padding:8px 12px;margin:6px 0}
.ans{font-size:14px;line-height:1.5} .psg{border:1px solid #e1e6ee;border-radius:8px;padding:8px 12px;margin:8px 0}
.cite{margin:0 0 4px;font-size:13px} .txt{white-space:pre-wrap;font-size:13px;line-height:1.6}
.txt[dir=rtl]{font-family:"Segoe UI","Noto Naskh Arabic","Arial",sans-serif;font-size:14px}
ul.lim{font-size:12.5px;padding-left:18px} footer{padding:8px 32px;color:#5b6475;font-size:11.5px}
@media print{body{background:#fff}.page{border:none;margin:0;max-width:none}header{-webkit-print-color-adjust:exact;
 print-color-adjust:exact}.psg,table,svg{break-inside:avoid}}
"""


def build(data, f: A.Filters, by_nat: bool = False, answer=None, colours: dict[str, str] | None = None,
          settings_rows: list[dict] | None = None, now: datetime | None = None) -> str:
    """The whole report as one HTML page (a string)."""
    now = now or datetime.now(BAHRAIN)
    names = dict(zip(data.labels["code"], data.labels["name"], strict=True))
    codes, dropped = cd.usable_codes(data.cpi, f)
    colours = colours or {}
    measure_label = E.MEASURES[f.measure]["label"]
    period = f"{pd.Timestamp(f.start):%b %Y} – {pd.Timestamp(f.end):%b %Y}"

    sel = [("Households", HOUSEHOLDS[f.population]), ("Period", period),
           ("Categories", ", ".join(f"{c} {E.display_name(names.get(c, c))}" for c in codes) or "–"),
           ("Chart measure", measure_label), ("Latest month in the data", f"{pd.Timestamp(config.DATA_END):%B %Y}")]
    sel_html = "".join(f"<tr><td>{esc(k)}</td><td>{esc(v)}</td></tr>" for k, v in sel)

    figs = summary_frame(data, f)
    if figs.empty:
        figs_html = "<p class='muted'>No figures for this selection.</p>"
    else:
        head = "".join(f"<th>{esc(c)}</th>" for c in figs.columns)
        body = ""
        for _, r in figs.iterrows():
            cells = []
            for c in figs.columns:
                v = r[c]
                if c == "Price level":
                    cells.append(f"<td class='n'>{'' if pd.isna(v) else f'{v:.1f}'}</td>")
                elif c.endswith("(%)"):
                    cells.append(f"<td class='n'>{'–' if pd.isna(v) else f'{v:+.1f}%'}</td>")
                else:
                    cells.append(f"<td>{esc(v)}</td>")
            body += "<tr>" + "".join(cells) + "</tr>"
        figs_html = f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"
        cov = cd.data_coverage(data.cpi, f)
        if cov["missing"]:
            figs_html += (f"<p class='muted'>{cov['missing']} months with no published value are left empty, "
                          "never estimated.</p>")

    badge = {"overall": "●", "up": "▲", "down": "▼", "driver": "◆"}
    finds = "".join(f"<p class='find'>{badge.get(k, '●')} {inline(t)}</p>"
                    for k, t in findings(data, f)) or "<p class='muted'>No findings for this selection.</p>"

    trend = cd.trend(data.cpi, f)
    line = line_chart(trend, f, colours)
    comp = cd.comparison(data.cpi, f, by_nat)
    bars = bar_chart(comp, f, colours, by_nat)
    charts = (f"<h3>How have prices changed over time? <span class='muted'>{esc(period)} · {esc(measure_label)}</span></h3>"
              + (line + legend(codes, names, colours) if line else "<p class='muted'>No values to chart.</p>")
              + f"<h3>How do the categories compare? <span class='muted'>{pd.Timestamp(f.end):%B %Y}</span></h3>"
              + (bars if bars else "<p class='muted'>No values to compare.</p>"))

    notes = []
    flagged = cd.flagged_values(data.discrepancies, f, by_nat)
    if len(flagged):
        many = len(flagged) > 1
        notes.append(f"{len(flagged)} Dataset 2 value{'s' if many else ''} for {cd.month_span(flagged['period'])} "
                     f"used here differ{'' if many else 's'} from iGA's own published table by up to "
                     f"{flagged['difference'].abs().max():.1f} points; rows marked ⚠ use "
                     f"{'them' if many else 'it'}.")
    if dropped:
        notes.append("Not published for these households, so left out: " + ", ".join(dropped) + ".")
    reason = E.selection_reason(data.cpi, f)
    if reason:
        notes.append(reason)
    elif f.population != config.NATIONAL:
        have = data.cpi[(data.cpi["population"] == f.population) & data.cpi["index"].notna()]
        first = pd.Timestamp(have["period"].min())
        if pd.Timestamp(f.start) < first:
            notes.append(f"{HOUSEHOLDS[f.population]}: figures start in {first:%B %Y}, so the charts start there.")
    notes_html = "".join(f"<p class='warn'>{esc(n)}</p>" for n in notes) or "<p class='muted'>None for this selection.</p>"
    limits = "".join(f"<li>{inline(t)}</li>" for t in E.LIMITS)

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>PriceLens BH · Summary report · {esc(HOUSEHOLDS[f.population])} · {esc(period)}</title>
<style>{CSS}</style></head>
<body><div class="page">
<header><p class="k">BAHRAIN COST-OF-LIVING MONITOR</p><h1>PriceLens BH · Summary report</h1>
<p>{esc(HOUSEHOLDS[f.population])} · {esc(period)} · generated {now:%d/%m/%Y %H:%M} (Bahrain time)</p></header>
<section><h2>Your selection</h2><table class="sel"><tbody>{sel_html}</tbody></table></section>
<section><h2>Key figures · {pd.Timestamp(f.end):%B %Y}</h2>{figs_html}</section>
<section><h2>In plain words</h2>{finds}</section>
<section><h2>Charts</h2>{charts}</section>
<section><h2>Last question and its sources</h2>{_answer_section(answer)}</section>
<section><h2>Data notes</h2>{notes_html}</section>
<section><h2>Model and settings</h2>{_settings_table(answer, settings_rows)}</section>
<section><h2>Before you quote a figure</h2><ul class="lim">{limits}</ul></section>
<footer><p>{esc(config.ATTRIBUTION)}</p><p>{esc(config.OWN_ANALYSIS_NOTE)}</p>
<p>PriceLens BH · IT8413 Group G2 · https://pricelens-bh.streamlit.app</p></footer>
</div></body></html>
"""
