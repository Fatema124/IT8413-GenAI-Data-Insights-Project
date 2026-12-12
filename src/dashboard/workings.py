"""How each figure in an answer was calculated: the formula with the real numbers.

Feedback of 6 December 2026: the app showed the data each answer used, but not the calculation. Under every
answer the app now writes, for each tool call that computed something, the formula with the stored values put
in, for example

    Health, National: (104.3 − 104.4108) ÷ 104.4108 × 100 = −0.11%, shown as −0.1%

The lines are built by code from the tool results (and, for averages, from the same stored months the tool
averaged), never by the model, so they are always the calculation the app really did (brief F4). A tool that
only looks up a published value says so ("no calculation").

    from src.dashboard.workings import calculation_lines
    lines = calculation_lines(tool_name, tool_result, cpi=data.cpi)
"""
from __future__ import annotations

import pandas as pd

from src.pipeline import analytics as A
from src.pipeline import config

MINUS = "−"
TOP = 3                                   # rows shown for a ranking or the contributions


def num(x, decimals: int = 4) -> str:
    """A stored value as it is held, without trailing zeros: 104.4108, 104.3, 100."""
    text = f"{float(x):.{decimals}f}".rstrip("0").rstrip(".")
    return text.replace("-", MINUS)


def signed(x, decimals: int = 2) -> str:
    return f"{float(x):+.{decimals}f}".replace("-", MINUS)


def month(period) -> str:
    """'2026-08' -> 'Aug 2026'."""
    try:
        return f"{pd.Timestamp(str(period)[:7] + '-01'):%b %Y}"
    except (ValueError, TypeError):
        return str(period)


def _who(r: dict) -> str:
    return ", ".join(str(r[k]) for k in ("name", "population") if r.get(k))


def figure_line(r: dict) -> str | None:
    """One computed figure (get_change, get_index, a household row) as a formula with its numbers."""
    if r.get("status") not in (None, "ok") or r.get("current_index") is None:
        return None
    cur, measure = r["current_index"], r.get("measure")
    if measure == "index" or r.get("previous_index") is None:
        return f"{_who(r)}, {month(r.get('period'))}: published index {num(cur)} (no calculation)."
    prev = r["previous_index"]
    shown = f", shown as {r['display'].replace('-', MINUS)}" if r.get("display") else ""
    return (f"{_who(r)}: ({num(cur)} {MINUS} {num(prev)}) ÷ {num(prev)} × 100 = {signed(r['value'])}%{shown}"
            f"  [index {month(r.get('period'))} = {num(cur)}, {month(r.get('compared_with'))} = {num(prev)}]")


def _months_of(cpi: pd.DataFrame | None, code: str, population: str, year: int) -> list[float] | None:
    if cpi is None:
        return None
    try:
        s = A.series(cpi, code, population)
    except A.DataUnavailable:
        return None
    vals = s.reindex(pd.date_range(f"{year}-01-01", f"{year}-12-01", freq="MS"))
    return None if vals.isna().any() else [float(v) for v in vals]


def average_line(code: str, population: str, year: int, average: float, cpi: pd.DataFrame | None) -> str:
    vals = _months_of(cpi, code, population, int(year))
    if vals:
        return f"Average {year} = ({' + '.join(num(v) for v in vals)}) ÷ 12 = {num(average)}"
    return f"Average {year} = (sum of the 12 monthly index values) ÷ 12 = {num(average)}"


def calculation_lines(name: str, result: dict, cpi: pd.DataFrame | None = None) -> list[str]:
    """The calculation behind one tool call, as lines of text; [] when the call computed nothing."""
    if not isinstance(result, dict) or result.get("status") != "ok":
        return []
    r = result
    if name in ("get_change", "get_index"):
        line = figure_line(r)
        return [line] if line else []
    if name == "compare_households":
        return [line for h in r.get("households", []) if (line := figure_line(h))]
    if name == "get_annual_average":
        return [f"{_who(r)}: " + average_line(r["code"], r.get("population", config.NATIONAL), r["year"],
                                               r["annual_average"], cpi)]
    if name == "compare_annual_averages":
        years = sorted(int(k.split("_")[1]) for k in r if k.startswith("average_") and k.split("_")[1].isdigit())
        if len(years) != 2:
            return []
        a, b = (r[f"average_{y}"] for y in years)
        pop = r.get("population", config.NATIONAL)
        return [f"{_who(r)}:",
                *(average_line(r["code"], pop, y, r[f"average_{y}"], cpi) for y in years),
                f"Change = ({num(b)} {MINUS} {num(a)}) ÷ {num(a)} × 100 = {signed(r['change_pct'])}%"]
    if name == "rank_categories":
        rows = r.get("ranking") or []
        if r.get("measure") == "index":
            return [f"Ranked by the published index for {month(r.get('month'))} (no calculation)."]
        then = month(rows[0].get("compared_with")) if rows else "then"
        out = [f"Each category: (index {month(r.get('month'))} {MINUS} index {then}) ÷ index {then} × 100, "
               f"then sorted; the top {min(TOP, len(rows))}:"]
        for row in rows[:TOP]:
            if row.get("previous_index") is not None:
                out.append(f"{row['name']}: ({num(row['current_index'])} {MINUS} {num(row['previous_index'])}) ÷ "
                           f"{num(row['previous_index'])} × 100 = {signed(row['value'])}%")
        return out
    if name == "get_contributions":
        rows = [x for x in (r.get("contributions") or []) if x.get("contribution_pts") is not None]
        out = [f"Contribution = weight × (index now {MINUS} index a year ago) ÷ headline a year ago "
               f"(weights: iGA Table 2.01); the top {min(TOP, len(rows))}:"]
        p = r.get("month")
        try:
            prev = pd.Timestamp(str(p)[:7] + "-01") - pd.DateOffset(months=12)
            head_prev = A.index_value(cpi, config.HEADLINE_CODE, prev) if cpi is not None else None
        except (A.DataUnavailable, ValueError, TypeError):
            head_prev = None
        for row in rows[:TOP]:
            try:
                cur = A.index_value(cpi, row["code"], p) if cpi is not None else None
                old = A.index_value(cpi, row["code"], prev) if cpi is not None else None
            except (A.DataUnavailable, ValueError, TypeError):
                cur = old = None
            if None in (cur, old, head_prev):
                out.append(f"{row['name']}: weight {num(row['weight'])}% → {num(row['contribution_pts'], 2)} points")
            else:
                out.append(f"{row['name']}: {num(row['weight'])}% × ({num(cur)} {MINUS} {num(old)}) ÷ {num(head_prev)} "
                           f"= {num(row['contribution_pts'], 2)} points")
        out.append(f"Sum of all contributions = {num(r['sum_of_contributions'], 2)} points, against the published "
                   f"headline change of {signed(r['headline_yoy'])}% (the method is an approximation).")
        return out
    if name == "calculate":
        args = r.get("arguments") or {}
        a, b, op = args.get("a"), args.get("b"), r.get("operation")
        if a is None or b is None:
            return []
        form = {"difference": f"{num(a)} {MINUS} {num(b)}",
                "percent_change": f"({num(b)} {MINUS} {num(a)}) ÷ {num(a)} × 100",
                "ratio": f"{num(a)} ÷ {num(b)}"}.get(op)
        return [f"{form} = {r.get('display', num(r.get('value')))}"] if form else []
    if name == "get_series":
        points = r.get("points") or []
        if not points:
            return []
        span = f"{month(points[0].get('month'))} to {month(points[-1].get('month'))}"
        each = {"index": "the published index (no calculation)",
                "yoy": f"(index {MINUS} index 12 months before) ÷ index 12 months before × 100",
                "mom": f"(index {MINUS} index 1 month before) ÷ index 1 month before × 100",
                "base": f"(index {MINUS} 100) ÷ 100 × 100, against April 2019 = 100"}.get(r.get("measure"))
        out = [f"{_who(r)}, {span}: each month = {each}." if each else f"{_who(r)}, {span}."]
        hi, lo = r.get("highest") or {}, r.get("lowest") or {}
        unit = "" if r.get("measure") == "index" else "%"
        if hi.get("value") is not None and lo.get("value") is not None:
            out.append(f"Highest: {month(hi.get('month'))} = {num(hi['value'], 2)}{unit}; "
                       f"lowest: {month(lo.get('month'))} = {num(lo['value'], 2)}{unit} (read from the list).")
        return out
    return []


def answer_lines(tool_calls, cpi: pd.DataFrame | None = None) -> list[str]:
    """Every calculation behind an answer, in the order the tools were called, without repeats."""
    out: list[str] = []
    for call in tool_calls:
        for line in calculation_lines(call.name, call.result, cpi):
            if line not in out:
                out.append(line)
    return out
