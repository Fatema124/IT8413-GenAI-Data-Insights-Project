"""Small inline SVG graphics for the dashboard: the header chart and the key-number cards' charts.

They are drawn from the real data (no decoration without meaning) and returned
as SVG strings, so they can sit inside the HTML cards. Pure Python, unit-tested.
"""
from __future__ import annotations

import html
import itertools
import math

import pandas as pd

_ids = itertools.count(1)


def _ok(v) -> bool:
    return v is not None and not (isinstance(v, float) and math.isnan(v))


# Key-number cards (spec of 18 December 2026): standard bar, column and line charts with their numbers written on
# them. The SVGs have no viewBox: x positions are percentages of the card's width and everything else is in
# pixels, so text never shrinks or stretches with the card (every number is TEXT px on any screen) and every
# chart is CARD_H px tall, so the four cards line up.
CARD_H = 150
TEXT = 11.5
INK, INK_2, MUTED, GRID, ZERO, GREY = "#1b2433", "#3b4456", "#6b7486", "#edf0f4", "#7d8798", "#9aa3b2"
UP_TEXT, DOWN_TEXT = "#c0392b", "#1f5fae"


def _title(month, text: str) -> str:
    """A hover label for one point: the month and its value (the browser shows it as a tooltip)."""
    m = f"{pd.Timestamp(month):%b %Y}" if month is not None else ""
    return f"<title>{html.escape(f'{m}: {text}' if m else text)}</title>"


def _p(x: float) -> str:
    return f"{x:.3f}%"


def nice_ticks(values, n: int = 3) -> list[float]:
    """Round axis values (steps of 1, 2, 2.5 or 5 × a power of ten) covering the values and 0, about n steps."""
    have = [float(v) for v in values if _ok(v)] + [0.0]
    lo, hi = min(have), max(have)
    raw = (hi - lo) / n or 1.0
    power = 10 ** math.floor(math.log10(raw))
    step = next(m * power for m in (1, 2, 2.5, 5, 10) if m * power >= raw - 1e-12)
    first, last = math.floor(lo / step + 1e-9), math.ceil(hi / step - 1e-9)
    return [round(k * step, 6) for k in range(first, last + 1)]


def pct_tick(v: float) -> str:
    """An axis value as a % change: 0%, +1%, −0.5% (a true minus sign)."""
    if abs(v) < 1e-9:
        return "0%"
    return f"{'+' if v > 0 else '−'}{abs(v):g}%"


def _axis(ticks: list[float], y) -> str:
    """The values up the left side of a chart, at the same heights as its grid lines."""
    return ("<div class='yax'>" + "".join(f"<span style='top:{y(v):.1f}px'>{pct_tick(v)}</span>" for v in ticks)
            + "</div>")


def level_bars(bars: list[dict], change: dict | None = None, height: int = CARD_H) -> str:
    """Cards 1 and 4: the price level as columns from 0, each value written above its column and its month under it.

    bars: {"value": float or None, "text": "104.2", "lines": ["Aug 2026", "now"], "short": ["Aug", "2026"],
           "fill": colour, "strong": bool (value in the card's colour), "tip": hover text}.
           "short" is shown instead of "lines" when the card is narrow (CSS container query), so labels never
           run into each other.
    change: {"text": "+2.9%", "kind": "up" | "down" | "flat"}, written between the two columns (card 4).
    """
    if not bars or not any(_ok(b.get("value")) for b in bars):
        return ""
    y0, y1 = 24, height - 34                       # room for the values above and two label lines below
    top = max(float(b["value"]) for b in bars if _ok(b.get("value")))
    n = len(bars)
    slot = 100 / n
    centres = [22.0, 78.0] if n == 2 else [slot * (i + 0.5) for i in range(n)]   # two columns: room between
    width = 24.0 if n == 2 else slot * 0.46
    out = [f"<div class='pl-kchart'><svg class='pl-kc' width='100%' height='{height}' role='img' "
           "xmlns='http://www.w3.org/2000/svg'>",
           f"<line x1='0%' y1='{y1}' x2='100%' y2='{y1}' stroke='{ZERO}' stroke-width='1'/>"]
    for i, b in enumerate(bars):
        cx = centres[i]
        lines = b.get("lines") or []
        if _ok(b.get("value")):
            h = max(2.0, float(b["value"]) / top * (y1 - y0))
            tip = f"<title>{html.escape(b.get('tip', ''))}</title>" if b.get("tip") else ""
            out.append(f"<rect class='pl-sb up' style='--i:{i * 3}' x='{_p(cx - width / 2)}' y='{y1 - h:.1f}' "
                       f"width='{_p(width)}' height='{h:.1f}' rx='3' fill='{b['fill']}'>{tip}</rect>")
            colour = b["fill"] if b.get("strong") else INK
            out.append(f"<text class='pl-kv' x='{_p(cx)}' y='{y1 - h - 7:.1f}' text-anchor='middle' "
                       f"font-size='{TEXT + 1.5}' font-weight='700' fill='{colour}'>{html.escape(b['text'])}</text>")
        else:
            out.append(f"<text class='pl-kv' x='{_p(cx)}' y='{y1 - 7}' text-anchor='middle' font-size='{TEXT}' "
                       f"fill='{MUTED}'>no data</text>")
        for variant, texts in (("w", lines), ("n", b.get("short") or lines)):
            for k, line in enumerate(texts[:2]):
                out.append(f"<text class='{variant}' x='{_p(cx)}' y='{y1 + 15 + 14 * k}' text-anchor='middle' "
                           f"font-size='{TEXT}' font-weight='{650 if k == 0 else 400}' "
                           f"fill='{INK_2 if k == 0 else MUTED}'>{html.escape(line)}</text>")
    if change and n == 2:                          # the change between the two columns: the card's number
        colour = {"up": UP_TEXT, "down": DOWN_TEXT}.get(change.get("kind"), MUTED)
        mid = y0 + (y1 - y0) * 0.45
        out.append(f"<line class='pl-kchg' x1='{_p(centres[0] + width / 2 + 3)}' y1='{mid + 6:.1f}' "
                   f"x2='{_p(centres[1] - width / 2 - 3)}' y2='{mid + 6:.1f}' stroke='{colour}' stroke-width='1.4' "
                   "stroke-dasharray='3 3' opacity='0.55'/>")
        out.append(f"<text class='pl-kchg' x='50%' y='{mid:.1f}' text-anchor='middle' font-size='{TEXT + 2}' "
                   f"font-weight='750' fill='{colour}'>{html.escape(change['text'])}</text>")
        out.append(f"<text class='pl-kchg' x='50%' y='{mid + 20:.1f}' text-anchor='middle' "
                   f"font-size='{TEXT}' fill='{MUTED}'>change</text>")
    out.append("</svg></div>")
    return "".join(out)


def change_columns(values: list, months: list, height: int = CARD_H, up: str = "#e34948",
                   down: str = "#2a78d6") -> str:
    """Card 2: month-on-month % as columns, red above a solid 0% line (rose), blue below (fell), grey when the
    change is 0.0% (no change); % values up the left side and each month's initial under its column."""
    vals = [float(v) if _ok(v) else None for v in values]
    if not any(v is not None for v in vals):
        return ""
    ticks = nice_ticks(vals)
    lo, hi = ticks[0], ticks[-1]
    y0, y1 = 8, height - 22

    def y(v):
        return y0 + (hi - v) / ((hi - lo) or 1) * (y1 - y0)

    n = len(vals)
    slot = 100 / n
    width = slot * 0.62
    out = [f"<div class='pl-kchart axis'>{_axis(ticks, y)}<svg class='pl-kc' width='100%' height='{height}' "
           "role='img' xmlns='http://www.w3.org/2000/svg'>"]
    out += [f"<line x1='0%' y1='{y(t):.1f}' x2='100%' y2='{y(t):.1f}' stroke='{GRID}' stroke-width='1'/>"
            for t in ticks if abs(t) > 1e-9]
    for i, (v, m) in enumerate(zip(vals, months)):
        x = slot * i + (slot - width) / 2
        if v is None:
            continue
        if round(v, 1) == 0:                      # 0.0%: neither rose nor fell
            out.append(f"<rect class='pl-zero' x='{_p(x)}' y='{y(0) - 1.5:.1f}' width='{_p(width)}' height='3' "
                       f"rx='1.5' fill='{GREY}'>{_title(m, '0.0% (no change)')}</rect>")
            continue
        top, bottom = (y(v), y(0)) if v > 0 else (y(0), y(v))
        kind = "up" if v > 0 else "down"
        out.append(f"<rect class='pl-sb {kind}' style='--i:{i}' x='{_p(x)}' y='{top:.1f}' width='{_p(width)}' "
                   f"height='{max(1.5, bottom - top):.1f}' rx='1.5' fill='{up if v > 0 else down}'>"
                   f"{_title(m, f'{v:+.1f}%')}</rect>")
    out.append(f"<line x1='0%' y1='{y(0):.1f}' x2='100%' y2='{y(0):.1f}' stroke='{ZERO}' stroke-width='1.2'/>")
    for i, m in enumerate(months):
        letter = f"{pd.Timestamp(m):%b}"[0]                # S O N D J F M A M J J A
        alt = " class='alt'" if (n - 1 - i) % 2 else ""   # on a narrow card every second letter, ending on the last
        out.append(f"<text{alt} x='{_p(slot * (i + 0.5))}' y='{height - 6}' text-anchor='middle' "
                   f"font-size='{TEXT}' font-weight='600' fill='{MUTED}'>{letter}"
                   f"<title>{pd.Timestamp(m):%B %Y}</title></text>")
    out.append("</svg></div>")
    return "".join(out)


def trend_line(values: list, months: list, colour: str, ticks_at: list, end_text: str = "",
               derived: set | None = None, height: int = CARD_H) -> str:
    """Card 3: year-on-year % as a line, with % values up the left side, faint grid lines, a dashed 0% line,
    dates along the bottom (ticks_at) and the last value written by the last point. Derived months (2010) are
    dotted and marked "(derived)" on hover; a missing month leaves a gap."""
    vals = [float(v) if _ok(v) else None for v in values]
    have = [v for v in vals if v is not None]
    if len(have) < 2:
        return ""
    derived = derived or set()
    ticks = nice_ticks(vals)
    lo, hi = ticks[0], ticks[-1]
    y0, y1 = 16, height - 22
    n = len(vals)

    def y(v):
        return y0 + (hi - v) / ((hi - lo) or 1) * (y1 - y0)

    def x(i):
        return 2 + 96 * i / (n - 1)

    out = [f"<div class='pl-kchart axis'>{_axis(ticks, y)}<svg class='pl-kc' width='100%' height='{height}' "
           f"role='img' xmlns='http://www.w3.org/2000/svg' style='--n:{n}'>"]
    out += [f"<line x1='0%' y1='{y(t):.1f}' x2='100%' y2='{y(t):.1f}' stroke='{GRID}' stroke-width='1'/>"
            for t in ticks if abs(t) > 1e-9]
    out.append(f"<line x1='0%' y1='{y(0):.1f}' x2='100%' y2='{y(0):.1f}' stroke='{ZERO}' stroke-width='1' "
               "stroke-dasharray='4 3'/>")
    for i in range(n - 1):
        a, b = vals[i], vals[i + 1]
        if a is None or b is None:
            continue
        dotted = months[i] in derived or months[i + 1] in derived
        style = ("class='pl-kseg-d' stroke-dasharray='2 3'" if dotted else
                 f"class='pl-kseg' pathLength='1' style='--i:{i}'")
        out.append(f"<line {style} x1='{_p(x(i))}' y1='{y(a):.1f}' x2='{_p(x(i + 1))}' y2='{y(b):.1f}' "
                   f"stroke='{colour}' stroke-width='2.2' stroke-linecap='round'/>")
    first = next(i for i, v in enumerate(vals) if v is not None)
    last = max(i for i, v in enumerate(vals) if v is not None)
    out.append(f"<circle class='pl-kstart' cx='{_p(x(first))}' cy='{y(vals[first]):.1f}' r='3' fill='#ffffff' "
               f"stroke='{colour}' stroke-width='1.6'/>")
    ly = y(vals[last])
    out.append(f"<circle class='pl-kpulse' cx='{_p(x(last))}' cy='{ly:.1f}' r='3.4' fill='{colour}'/>")
    out.append(f"<circle class='pl-sdot' cx='{_p(x(last))}' cy='{ly:.1f}' r='3.8' fill='{colour}' "
               "stroke='#ffffff' stroke-width='1.6'/>")
    if end_text:                                   # the last value, by the last point
        ty = ly - 9 if ly - 9 > TEXT + 1 else ly + TEXT + 7
        out.append(f"<text class='pl-kv' x='{_p(x(last))}' y='{ty:.1f}' text-anchor='end' font-size='{TEXT + 1.5}' "
                   f"font-weight='700' fill='{colour}'>{html.escape(end_text)}</text>")
    for i, (v, m) in enumerate(zip(vals, months)):  # hover: each month's value
        if v is not None:
            tip = f"{v:+.1f}%" + (" (derived)" if m in derived else "")
            out.append(f"<circle class='pl-kh' cx='{_p(x(i))}' cy='{y(v):.1f}' r='3.4' fill='{colour}'>"
                       f"{_title(m, tip)}</circle>")
    pos = {pd.Timestamp(m): i for i, m in enumerate(months)}
    shown = [(pos[pd.Timestamp(t["month"])], t["text"]) for t in ticks_at if pd.Timestamp(t["month"]) in pos]
    for k, (i, text) in enumerate(shown):
        anchor = "start" if x(i) < 10 else "end" if x(i) > 90 else "middle"
        alt = " class='alt'" if k % 2 and len(shown) > 2 else ""    # on a narrow card every second date
        out.append(f"<text{alt} x='{_p(x(i))}' y='{height - 6}' text-anchor='{anchor}' font-size='{TEXT}' "
                   f"font-weight='600' fill='{MUTED}'>{html.escape(text)}</text>")
    out.append("</svg></div>")
    return "".join(out)


def hero_chart(series: pd.Series, derived: pd.Series, start, end, colour: str = "#8fbcf6",
               width: int = 520, height: int = 170) -> str:
    """Overall prices across all available months, with the selected period highlighted.

    The line draws itself once; derived months (2010) are dotted; the latest value pulses gently.
    """
    s = series.dropna()
    if len(s) < 2:
        return ""
    left, right, top, bottom = 34, 58, 22, 26
    lo, hi = min(s.min(), 100.0), max(s.max(), 100.0)
    lo, hi = lo - (hi - lo) * 0.08, hi + (hi - lo) * 0.08
    t0, t1 = s.index.min(), s.index.max()
    total = (t1 - t0).days or 1

    def px(t):
        return left + (width - left - right) * (pd.Timestamp(t) - t0).days / total

    def py(v):
        return top + (height - top - bottom) * (1 - (v - lo) / (hi - lo))

    der = derived.reindex(s.index).fillna(False).astype(bool)
    pub = s[~der]
    dpts = s[der]
    if len(dpts):                                # join the dotted part to the solid line
        dpts = pd.concat([dpts, pub.iloc[:1]])
    line = " ".join(f"{px(t):.1f},{py(v):.1f}" for t, v in pub.items())
    dline = " ".join(f"{px(t):.1f},{py(v):.1f}" for t, v in dpts.items())
    area = f"{px(s.index[0]):.1f},{height - bottom} " + " ".join(
        f"{px(t):.1f},{py(v):.1f}" for t, v in s.items()) + f" {px(s.index[-1]):.1f},{height - bottom}"
    x0, x1 = px(max(pd.Timestamp(start), t0)), px(min(pd.Timestamp(end), t1))
    ex, ey = px(s.index[-1]), py(s.iloc[-1])
    base_y = py(100)
    ticks = "".join(
        f"<text x='{px(pd.Timestamp(year=y, month=1, day=1)):.1f}' y='{height - 8}' class='pl-hx'>{y}</text>"
        for y in range(t0.year + (0 if t0.month == 1 else 1), t1.year + 1, max(1, (t1.year - t0.year) // 4)))
    gid = f"plh{next(_ids)}"
    return (
        f"<svg class='pl-hero-chart' viewBox='0 0 {width} {height}' xmlns='http://www.w3.org/2000/svg'>"
        f"<defs><linearGradient id='{gid}' x1='0' y1='0' x2='0' y2='1'>"
        f"<stop offset='0' stop-color='{colour}' stop-opacity='0.35'/>"
        f"<stop offset='1' stop-color='{colour}' stop-opacity='0'/></linearGradient></defs>"
        f"<rect x='{x0:.1f}' y='{top - 6}' width='{max(2.0, x1 - x0):.1f}' height='{height - top - bottom + 6}' "
        "rx='6' fill='#ffffff' fill-opacity='0.08' stroke='#ffffff' stroke-opacity='0.25' stroke-dasharray='3 3'/>"
        f"<text x='{(x0 + x1) / 2:.1f}' y='{top - 9}' class='pl-hsel' text-anchor='middle'>your period</text>"
        f"<line x1='{left}' y1='{base_y:.1f}' x2='{width - right}' y2='{base_y:.1f}' stroke='#ffffff' "
        "stroke-opacity='0.3' stroke-dasharray='4 4'/>"
        f"<text x='{left - 4}' y='{base_y + 4:.1f}' class='pl-hx' text-anchor='end'>100</text>"
        f"<polygon class='pl-harea' points='{area}' fill='url(#{gid})'/>"
        + (f"<polyline points='{dline}' fill='none' stroke='{colour}' stroke-width='2' "
           "stroke-dasharray='2 4' opacity='0.8'/>" if dline else "")
        + f"<polyline class='pl-hline' pathLength='1' points='{line}' fill='none' stroke='{colour}' "
        "stroke-width='2.5' stroke-linejoin='round' stroke-linecap='round'/>"
        f"<circle class='pl-hpulse' cx='{ex:.1f}' cy='{ey:.1f}' r='5' fill='none' stroke='{colour}' "
        "stroke-width='2'/>"
        f"<circle cx='{ex:.1f}' cy='{ey:.1f}' r='4.5' fill='{colour}' stroke='#13264a' stroke-width='2'/>"
        f"<text x='{ex + 9:.1f}' y='{ey + 4:.1f}' class='pl-hval'>{s.iloc[-1]:.1f}</text>"
        + ticks + "</svg>")
