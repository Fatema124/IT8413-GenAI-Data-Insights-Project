"""Check the prepared data against the proposal's ground-truth answers.

    python -m scripts.check_dev_answers

Every DEVELOPMENT question that uses the datasets is checked: 8, 10, 12, 13,
21, 23, 26, 28, 30 (answers) and 16, 19, 20 (must be declined). The checks follow
the test set as revised on 30/11/2026 (results/test_set_changes.csv). The other
development questions (2, 4, 6, 25) are answered from the documents only.

What the checks for 16, 19 and 20 prove: that the DATA cannot answer them,
and (Q16) that the model's tool layer reports "not_available" instead of a
number. They do not prove the model's final answer declines; that is F7
evidence from the evaluation runs, where the model's answers are scored.
The 15 held-out questions are deliberately left out: the proposal and the
brief (7.1) say they must not be run or used to guide changes before the
final evaluation.

Tolerances follow proposal Section 3: index values to 1 d.p. (+/-0.05) and
percentage changes +/-0.1.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from typing import Callable

from src.pipeline import analytics as A
from src.pipeline import config
from src.pipeline.run import PreparedData, build, load_prepared
from src.pipeline.tools import Toolbox

IDX, PCT = 0.05, config.GROUND_TRUTH_TOLERANCE


@dataclass
class Check:
    question: int
    what: str
    compute: Callable[[PreparedData], float | str]
    expected: float | str
    tol: float = 0.0


def _idx(code, period, pop=config.NATIONAL):
    return lambda d: A.index_value(d.cpi, code, period, pop)


def _chg(code, period, measure, pop=config.NATIONAL):
    return lambda d: A.change(d.cpi, code, period, measure, pop).value


def _largest_weight(d):
    w = d.weights[d.weights["level"] == 1]
    return w.loc[w["weight"].idxmax(), "code"]


def _prev(code, period, measure, pop=config.NATIONAL):
    """The stored index the change was computed from (shown in the answer)."""
    return lambda d: A.change(d.cpi, code, period, measure, pop).previous_index


def _declined(fn):
    """'yes' if the sources do not hold the value (the tool must decline, F7)."""
    def f(d):
        try:
            fn(d)
            return "no - a value was returned"
        except A.DataUnavailable:
            return "yes"
    return f


def _earliest(d):
    """Earliest published headline month (Table 1) and earliest derivable one (2010)."""
    h = d.cpi[(d.cpi["code"] == "0") & (d.cpi["population"] == config.NATIONAL) & d.cpi["index"].notna()]
    published = h[h["source"] != "D3-derived"]["period"].min()
    return f"{published:%Y-%m} / {h['period'].min():%Y-%m}"


def _flat_since(code, start, end, value):
    def f(d):
        s = A.series(d.cpi, code).loc[start:end]
        return "yes" if len(s) and (s.round(1) == value).all() else f"no ({s.round(1).unique()[:4]})"
    return f


def _contribution(code, period):
    def f(d):
        t = A.contributions(d.cpi, d.weights, period)
        return float(t.loc[t["code"] == code, "contribution_pts"].iloc[0])
    return f


def _most_negative(period):
    def f(d):
        t = A.contributions(d.cpi, d.weights, period)
        return t.loc[t["contribution_pts"].idxmin(), "code"]
    return f


def _largest_fall(period):
    def f(d):
        falls = {c: A.change(d.cpi, c, period, "yoy").value for c in [f"{i:02d}" for i in range(1, 13)]}
        return min(falls, key=falls.get)
    return f


# Test set revised on 30/11/2026 after the tutor's feedback (see results/test_set_changes.csv).
CHECKS = [
    Check(8, "03 Jul 2019 index (MoM compared with)", _prev("03", "2019-08", "mom"), 95.3, IDX),
    Check(8, "03 Aug 2018 index (YoY compared with)", _prev("03", "2019-08", "yoy"), 105.2, IDX),
    Check(8, "03 Aug 2019 month-on-month %", _chg("03", "2019-08", "mom"), 8.0, PCT),
    Check(8, "03 Aug 2019 year-on-year %", _chg("03", "2019-08", "yoy"), -2.2, PCT),
    Check(8, "03 Aug 2019 index", _idx("03", "2019-08"), 102.9, IDX),
    Check(8, "03 Aug 2019 vs base %", _chg("03", "2019-08", "base"), 2.9, PCT),
    Check(10, "Most negative contribution, Sep 2024", _most_negative("2024-09"), "01"),
    Check(10, "01 contribution Sep 2024 (points)", _contribution("01", "2024-09"), -0.53, 0.02),
    Check(10, "01 Sep 2024 year-on-year %", _chg("01", "2024-09", "yoy"), -3.4, PCT),
    Check(10, "Headline Sep 2024 year-on-year %", _chg("0", "2024-09", "yoy"), 0.39, 0.01),
    Check(10, "Largest % fall, Sep 2024", _largest_fall("2024-09"), "03"),
    Check(10, "03 Sep 2024 year-on-year %", _chg("03", "2024-09", "yoy"), -6.9, PCT),
    Check(10, "03 contribution Sep 2024 (points)", _contribution("03", "2024-09"), -0.28, 0.02),
    Check(12, "10 Aug 2023 index", _idx("10", "2023-08"), 105.9, IDX),
    Check(12, "10 Sep 2023 index", _idx("10", "2023-09"), 107.7, IDX),
    Check(12, "10 Sep 2023 month-on-month %", _chg("10", "2023-09", "mom"), 1.7, PCT),
    Check(13, "11 Jun 2020 index", _idx("11", "2020-06"), 89.9, IDX),
    Check(13, "11 Jun 2019 index", _idx("11", "2019-06"), 100.3, IDX),
    Check(13, "11 Jun 2020 year-on-year %", _chg("11", "2020-06", "yoy"), -10.4, PCT),
    # Q16 asks for a group (Fish and Seafood, 01.1.3) by nationality; Dataset 2 has divisions only.
    # Checked with group 01.1.2, which the synthetic test files also contain; 01.1.3 behaves the same.
    Check(16, "Tool: no group index by nationality (01.1.2, non-Bahraini)",
          lambda d: Toolbox(d).call("get_index", {"category": "01.1.2", "month": "2021-03",
                                                  "household": "non-Bahraini"})["status"], "not_available"),
    Check(19, "Data coverage: index numbers, no shop prices",
          lambda d: "yes" if not any("price" in c.lower() for c in d.cpi.columns)
          and set(d.cpi["population"]) <= set(config.POPULATIONS) else "no", "yes"),
    Check(20, "Data coverage: no headline CPI for Dec 2009",
          _declined(lambda d: A.index_value(d.cpi, "0", "2009-12")), "yes"),
    Check(20, "Earliest month: published / derived",
          lambda d: _earliest(d), "2011-01 / 2010-01"),
    Check(21, "Headline annual average 2019", lambda d: A.annual_average(d.cpi, "0", 2019)["annual_average"], 99.9, IDX),
    Check(21, "Headline annual average 2021", lambda d: A.annual_average(d.cpi, "0", 2021)["annual_average"], 97.0, IDX),
    Check(21, "Change 2019 -> 2021 annual average %",
          lambda d: A.compare_annual_averages(d.cpi, "0", 2019, 2021)["change_pct"], -2.9, PCT),
    Check(23, "01 Bahraini May 2019 -> Dec 2025 %",
          lambda d: (A.index_value(d.cpi, "01", "2025-12", "Bahraini") / A.index_value(d.cpi, "01", "2019-05", "Bahraini") - 1) * 100, 23.8, PCT),
    Check(23, "01 non-Bahraini May 2019 -> Dec 2025 %",
          lambda d: (A.index_value(d.cpi, "01", "2025-12", "Non-Bahraini") / A.index_value(d.cpi, "01", "2019-05", "Non-Bahraini") - 1) * 100, 26.5, PCT),
    Check(23, "07 Bahraini May 2019 -> Dec 2025 %",
          lambda d: (A.index_value(d.cpi, "07", "2025-12", "Bahraini") / A.index_value(d.cpi, "07", "2019-05", "Bahraini") - 1) * 100, 16.6, PCT),
    Check(23, "07 non-Bahraini May 2019 -> Dec 2025 %",
          lambda d: (A.index_value(d.cpi, "07", "2025-12", "Non-Bahraini") / A.index_value(d.cpi, "07", "2019-05", "Non-Bahraini") - 1) * 100, 9.9, PCT),
    Check(26, "Headline Mar 2020 index", _idx("0", "2020-03"), 98.5, IDX),
    Check(28, "01.1.2 Meat Jul 2023 index", _idx("01.1.2", "2023-07"), 114.0, IDX),
    Check(30, "Weight of division 07 (%)", lambda d: A.weight_of(d.weights, "07"), 17.84, 0.005),
]


def run(data: PreparedData, verbose: bool = True) -> list[dict]:
    results = []
    for c in CHECKS:
        try:
            got = c.compute(data)
            ok = (abs(got - c.expected) <= c.tol + 1e-9) if isinstance(c.expected, float) else got == c.expected
        except Exception as exc:  # a missing value is a failed check, not a crash
            got, ok = f"error: {exc}", False
        results.append({"question": c.question, "check": c.what, "expected": c.expected,
                        "got": round(got, 4) if isinstance(got, float) else got, "pass": ok})
        if verbose:
            shown = f"{got:.3f}" if isinstance(got, float) else got
            print(f"{'PASS' if ok else 'FAIL'}  Q{c.question:<3} {c.what:<42} expected {c.expected!s:<7} got {shown}")
    return results


def main() -> int:
    try:
        data = load_prepared()
    except FileNotFoundError:
        data = build()
    results = run(data)
    failed = [r for r in results if not r["pass"]]
    covered = sorted({c.question for c in CHECKS})
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed, covering development questions "
          f"{', '.join(map(str, covered))} (held-out set not run).")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
