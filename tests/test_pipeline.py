"""Tests for the data pipeline (F1) and analytics. Run: python -m pytest -q"""
from __future__ import annotations

import html
import math

import pandas as pd
import pytest

from scripts import check_dev_answers
from src.pipeline import analytics as A
from src.pipeline import config, labels, load
from src.pipeline.run import build, load_prepared, write_outputs
from tests.fixtures import make_all


@pytest.fixture(scope="session")
def data(tmp_path_factory):
    raw = make_all(tmp_path_factory.mktemp("raw"))
    return build(raw)


# ---------------------------------------------------------------- labels
@pytest.mark.parametrize("raw,expected", [
    ("1.1", "01.1"), ("01.1", "01.1"), ("4", "04"), ("1.1.2", "01.1.2"),
    ("10", "10"), ("12.1", "12.1"), ("0", "0"), ("00", "0"), (" 7 ", "07"), ("", None),
])
def test_code_normalisation(raw, expected):
    assert labels.normalise_code(raw) == expected


def test_headline_labels_recognised():
    for label in ["Consumers Price Index - CPI", "Consumer Price Indexs", "CPI"]:
        assert labels.resolve_code(None, label) == "0"


def test_header_line_breaks_removed():
    assert load.normalise_header("COICOP \nDivision & Group") == "coicop division & group"


@pytest.mark.parametrize("raw,expected", [("01 January", 1), ("09 September", 9), ("May", 5),
                                          ("8", 8), ("02 March", None)])
def test_month_labels(raw, expected):
    assert load.parse_month(raw) == expected


# ---------------------------------------------------------------- F1 preparation
def test_one_series_per_code_after_repadding(data):
    nat = data.cpi[(data.cpi["population"] == "National") & (data.cpi["source"] == "D1")]
    assert not any(c in set(nat["code"]) for c in ["1", "1.1", "4.5"])
    # every code has every month: re-padding joined pre/post June 2023 rows
    assert nat.groupby("code")["period"].nunique().eq(116).all()   # Jan 2017 - Aug 2026


def test_headline_single_code_and_name(data):
    head = data.cpi[data.cpi["code"] == "0"]
    assert head["name"].nunique() == 1
    assert set(head["population"]) == {"National", "Bahraini", "Non-Bahraini"}


def test_misspelling_not_used_as_name(data):
    assert data.cpi.loc[data.cpi["code"] == "06", "name"].unique().tolist() == ["Health"]


def test_missing_value_kept_missing_and_logged(data):
    v = data.cpi[(data.cpi["code"] == "08") & (data.cpi["period"] == "2024-05-01")
                 & (data.cpi["population"] == "National")]["index"]
    assert len(v) == 1 and math.isnan(v.iloc[0])
    q = data.quality
    assert (q["check"].str.contains("Missing") & (q["source"] == "D1")).any()
    with pytest.raises(A.DataUnavailable):
        A.index_value(data.cpi, "08", "2024-05")


def test_cutoff_to_august_2026(data):
    assert data.cpi["period"].max() == pd.Timestamp("2026-08-01")
    q = data.quality
    assert q["check"].str.contains("cut-off").sum() == 2


def test_zero_placeholder_becomes_missing(data):
    with pytest.raises(A.DataUnavailable):
        A.index_value(data.cpi, "04.2", "2018-06")
    assert A.index_value(data.cpi, "04.2", "2019-05") > 0


def test_table_201_crosscheck_and_table1_2020_explained(data):
    q = data.quality.set_index("check")
    assert q.loc["Dataset 1 values match iGA Table 2.01 (all codes, overlapping months)", "status"] == "ok"
    row = q.loc["Table 1 headline matches Dataset 1 where both exist"]
    assert row["status"] == "info" and "2020" in row["detail"]


def test_stored_precision_kept(data):
    assert A.index_value(data.cpi, "04.5", "2025-08") == pytest.approx(76.02)


def test_weights_loaded_in_percent(data):
    w = data.weights[data.weights["level"] == 1]
    assert len(w) == 12 and w["weight"].sum() == pytest.approx(100, abs=0.1)


def test_history_only_2011_2016(data):
    hist = data.cpi[data.cpi["source"] == "D3"]
    assert hist["period"].min() == pd.Timestamp("2011-01-01")
    assert hist["period"].max() == pd.Timestamp("2016-12-01")


def test_round_trip_processed_files(data, tmp_path):
    write_outputs(data, tmp_path)
    again = load_prepared(tmp_path)
    assert len(again.cpi) == len(data.cpi)
    assert again.cpi["code"].str.match(r"^(0|\d{2}(\.\d+)*)$").all()


# ---------------------------------------------------------------- analytics
def test_three_readings_differ_and_are_labelled(data):
    figs = {m: A.change(data.cpi, "04.5", "2026-08", m) for m in ("mom", "yoy", "base")}
    assert figs["mom"].compared_with == "2026-07"
    assert figs["yoy"].compared_with == "2025-08"
    assert figs["base"].compared_with == "2019-04"
    assert len({round(f.value, 1) for f in figs.values()}) == 3


def test_nationality_comparison_declines_before_may_2019(data):
    t = A.compare_populations(data.cpi, "01", "2019-03", "index")
    assert t.loc[t["population"] == "Bahraini", "display"].iloc[0] == "not available"


def test_annual_average_refuses_incomplete_year(data):
    with pytest.raises(A.DataUnavailable):
        A.annual_average(data.cpi, "0", 2026)   # data end in August


def test_forecast_months_unavailable(data):
    with pytest.raises(A.DataUnavailable):
        A.index_value(data.cpi, "0", "2026-12")


def test_filters_drive_every_display(data):
    f = A.Filters(pd.Timestamp("2024-01-01"), pd.Timestamp("2025-06-01"), ["01", "07"], "Bahraini")
    sel = A.apply_filters(data.cpi, f)
    assert set(sel["code"]) == {"01", "07"} and set(sel["population"]) == {"Bahraini"}
    assert sel["period"].min() == f.start and sel["period"].max() == f.end


def test_priority_table_has_all_divisions(data):
    t = A.priority_table(data.cpi, data.weights, "2026-08")
    assert len(t) == 12 and t["criteria_met"].between(0, 4).all()
    assert t.loc[t["code"] == "04", "flag_large_weight"].item()


def test_contributions_cover_divisions(data):
    c = A.contributions(data.cpi, data.weights, "2026-08")
    assert len(c) == 12 and "headline_yoy" in c.attrs


# ---------------------------------------------------------------- answer checker
# Q10 (weighted contributions) needs iGA's full weight table; it is checked on the real data only.
PLANTED_QUESTIONS = {8, 12, 13, 16, 19, 20, 23, 26, 28, 30}


def test_dev_checker_passes_on_planted_values(data):
    results = check_dev_answers.run(data, verbose=False)
    planted = [r for r in results if r["question"] in PLANTED_QUESTIONS]
    assert planted and all(r["pass"] for r in planted), [r for r in planted if not r["pass"]]


def test_checker_excludes_held_out():
    held_out = {1, 3, 5, 7, 9, 11, 14, 15, 17, 18, 22, 24, 27, 29, 31}
    assert not {c.question for c in check_dev_answers.CHECKS} & held_out


def test_checker_covers_every_development_question_that_uses_data():
    data_dev = {8, 10, 12, 13, 16, 19, 20, 21, 23, 26, 28, 30}   # 2, 4, 6, 25 are document-only
    assert {c.question for c in check_dev_answers.CHECKS} == data_dev


# ---------------------------------------------------------------- dashboard data (F2/F3)
from src.dashboard import chart_data as cd  # noqa: E402


@pytest.fixture
def filt():
    return A.Filters(pd.Timestamp("2024-09-01"), pd.Timestamp("2026-08-01"), ["0", "01", "04.5"], "National", "yoy")


def test_trend_respects_time_and_categories(data, filt):
    t = cd.trend(data.cpi, filt)
    assert set(t["code"]) == {"0", "01", "04.5"}
    assert t["period"].min() == filt.start and t["period"].max() == filt.end


def test_groups_dropped_for_nationality(data, filt):
    filt.population = "Bahraini"
    keep, dropped = cd.usable_codes(data.cpi, filt)
    assert keep == ["0", "01"] and dropped == ["04.5"]
    assert set(cd.trend(data.cpi, filt)["code"]) == {"0", "01"}


def test_comparison_uses_end_month(data, filt):
    c = cd.comparison(data.cpi, filt)
    expected = A.change(data.cpi, "04.5", "2026-08", "yoy").value
    assert c.loc[c["code"] == "04.5", "value"].item() == pytest.approx(expected)
    by_nat = cd.comparison(data.cpi, filt, by_nationality=True)
    assert set(by_nat["group"]) == {"National", "Bahraini", "Non-Bahraini"}


def test_basket_highlights_the_selection(data, filt):
    comp = cd.basket(data.cpi, data.weights, filt)
    assert len(comp) == 12 and comp["weight"].sum() == pytest.approx(100, abs=0.1)
    assert set(comp.loc[comp["selected"], "code"]) == {"01", "04"}     # 04.5 belongs to division 04


def test_changing_end_month_changes_every_chart(data, filt):
    a = (cd.comparison(data.cpi, filt)["value"].tolist(),
         cd.basket(data.cpi, data.weights, filt)["contribution_pts"].dropna().tolist())
    filt.end = pd.Timestamp("2025-12-01")
    b = (cd.comparison(data.cpi, filt)["value"].tolist(),
         cd.basket(data.cpi, data.weights, filt)["contribution_pts"].dropna().tolist())
    assert a[0] != b[0] and a[1] != b[1]


# ---------------------------------------------------------------- Dataset 3 download check
def test_download_check_accepts_expected_layout(tmp_path):
    from scripts import download_sources
    raw = make_all(tmp_path / "raw")
    assert download_sources.check(raw / config.RAW_FILES["D3"])   # sheets present; hash differs -> warning only


def test_headline_history_reaches_2011(data):
    h = data.cpi[(data.cpi["code"] == "0") & (data.cpi["population"] == config.NATIONAL)]
    assert h[h["source"] == "D3"]["period"].min() == pd.Timestamp("2011-01-01")   # published
    assert "Dataset 3" in A.change(data.cpi, "0", "2017-01", "yoy").sources


# ---------------------------------------------------------------- 2010 derived (proposal Section 1, Q20)
def test_2010_derived_from_12_month_changes(data):
    h = data.cpi[(data.cpi["code"] == "0") & (data.cpi["population"] == config.NATIONAL)].set_index("period")
    derived = h[h["source"] == "D3-derived"]
    assert list(derived.index) == list(pd.date_range("2010-01-01", "2010-12-01", freq="MS"))
    # the fixture's hidden 2010 values were 84.1 ... 85.2; the derivation recovers them
    assert abs(derived.loc["2010-03-01", "index"] - 84.3) < 1e-6
    assert "derived" in A.change(data.cpi, "0", "2010-03", "index").sources
    with pytest.raises(A.DataUnavailable):                      # nothing before 2010 (Q20)
        A.index_value(data.cpi, "0", "2009-12")
    q = data.quality.set_index("check")
    assert q.loc["2010 headline derived from Table 1's 12-month changes", "status"] == "ok"


def test_dataset3_fingerprint_recorded(data):
    q = data.quality.set_index("check")
    assert q.loc[config.D3_FINGERPRINT_CHECK, "status"] == "warning"   # the fixture is not iGA's file


# ---------------------------------------------------------------- data caution (audit bug 1 and 2)
def _f(start, end, codes, pop, measure):
    return A.Filters(pd.Timestamp(start), pd.Timestamp(end), codes, pop, measure)


def test_caution_covers_yoy_computed_from_flagged_month(data):
    # Jan-Jun 2023 year-on-year compares with Jan-Jun 2022; Jan 2022 is the planted discrepancy
    flags = cd.flagged_values(data.discrepancies, _f("2023-01-01", "2023-06-01", ["07"], "Non-Bahraini", "yoy"))
    assert (pd.Timestamp("2022-01-01") in set(flags["period"])) and set(flags["code"]) == {"07"}
    assert "year-on-year" in cd.caution_text(flags)


def test_caution_covers_mom_comparison_month(data):
    flags = cd.flagged_values(data.discrepancies, _f("2022-02-01", "2022-04-01", ["07"], "Non-Bahraini", "mom"))
    assert pd.Timestamp("2022-01-01") in set(flags["period"])


def test_no_caution_when_no_flagged_value_is_used(data):
    assert cd.flagged_values(data.discrepancies, _f("2023-01-01", "2023-06-01", ["07"], "Non-Bahraini", "index")).empty
    assert cd.flagged_values(data.discrepancies, _f("2022-01-01", "2022-06-01", ["07"], "National", "yoy")).empty


def test_caution_for_household_comparison_chart(data):
    f = _f("2021-06-01", "2022-01-01", ["07"], "National", "index")
    assert cd.flagged_values(data.discrepancies, f).empty
    assert not cd.flagged_values(data.discrepancies, f, by_nationality=True).empty


def test_plain_words_flag_only_figures_that_read_a_flagged_month(data):
    # Jan 2022 non-Bahraini Transport is the planted discrepancy
    whole = _f("2021-01-01", "2026-08-01", ["07"], "Non-Bahraini", "yoy")
    assert not cd.flagged_values(data.discrepancies, whole).empty      # the period does use it ...
    assert cd.end_month_flagged_codes(data.discrepancies, whole, "yoy") == set()   # ... Aug 2026 yoy does not
    assert cd.end_month_flagged_codes(data.discrepancies, _f("2022-06-01", "2023-01-01", ["07"],
                                                             "Non-Bahraini", "yoy"), "yoy") == {"07"}
    assert cd.end_month_flagged_codes(data.discrepancies, _f("2022-06-01", "2023-01-01", ["07"],
                                                             "Non-Bahraini", "mom"), "mom") == set()
    assert cd.end_month_flagged_codes(data.discrepancies, _f("2021-06-01", "2022-01-01", ["07"],
                                                             "National", "yoy"), "yoy") == set()


def test_summary_table_flags_only_rows_that_read_a_flagged_month(data):
    f = _f("2021-01-01", "2026-08-01", ["0", "07"], "Non-Bahraini", "yoy")
    summary = cd.selection_summary(data.cpi, f)
    assert cd.summary_flagged_codes(data.discrepancies, f, summary) == set()
    f = _f("2022-01-01", "2026-08-01", ["0", "07"], "Non-Bahraini", "yoy")   # 'over your period' starts Jan 2022
    summary = cd.selection_summary(data.cpi, f)
    assert cd.summary_flagged_codes(data.discrepancies, f, summary) == {"07"}


def test_year_table_marks_averages_and_change_built_on_flagged_values(data):
    f = _f("2022-01-01", "2023-12-01", ["0", "07"], "Non-Bahraini", "index")
    t = cd.annual_table(data.cpi, f)
    notes = dict(zip(t["code"], cd.annual_table_notes(t, data.discrepancies, f.population), strict=True))
    assert notes["0"] == ""
    assert notes["07"].startswith("⚠") and "2022 average" in notes["07"] and "2023 vs 2022" in notes["07"]
    # the change column alone: 2022 is the year before, not shown, but still feeds 2023 vs 2022
    f = _f("2023-01-01", "2023-12-01", ["07"], "Non-Bahraini", "index")
    t = cd.annual_table(data.cpi, f)
    (note,) = cd.annual_table_notes(t, data.discrepancies, f.population)
    assert "2022 average" not in note and "2023 vs 2022" in note
    f = _f("2024-01-01", "2025-12-01", ["07"], "Non-Bahraini", "index")
    t = cd.annual_table(data.cpi, f)
    assert cd.annual_table_notes(t, data.discrepancies, f.population) == [""]
    f = _f("2022-01-01", "2023-12-01", ["07"], "National", "index")
    t = cd.annual_table(data.cpi, f)
    assert cd.annual_table_notes(t, data.discrepancies, f.population) == [""]


def test_priority_table_caution_uses_end_and_year_before(data):
    assert not cd.priority_flagged(data.discrepancies, _f("2022-06-01", "2023-01-01", ["0"], "National", "yoy")).empty
    assert cd.priority_flagged(data.discrepancies, _f("2023-06-01", "2023-08-01", ["0"], "National", "yoy")).empty


# ---------------------------------------------------------------- model tools (audit integration risks 4, 5)
@pytest.fixture(scope="session")
def tools(data):
    from src.pipeline.tools import Toolbox
    return Toolbox(data)


@pytest.mark.parametrize("args,code", [
    ({"category": "4.5"}, "04.5"), ({"category": "04.5"}, "04.5"), ({"category": "transport"}, "07"),
    ({"category": "Headline"}, "0"), ({"category": "07"}, "07"),
    ({"category": "food"}, "01"), ({"category": "Food"}, "01"), ({"category": "01.1"}, "01.1"),
    ({"category": "meat"}, "01.1.2"),
])
def test_tools_resolve_categories(tools, args, code):
    r = tools.call("get_index", {**args, "month": "2026-08"})
    assert r["status"] == "ok" and r["code"] == code


@pytest.mark.parametrize("month", ["2026-08", "2026/8", "08/2026", "Aug 2026", "August 2026", "2026 August", "latest"])
def test_tools_read_months(tools, month):
    assert tools.call("get_index", {"category": "0", "month": month})["period"] == "2026-08"


def test_tools_households_and_refusal_types(tools):
    assert tools.call("get_index", {"category": "11", "month": "2026-08", "household": "non bahraini"})["value"] == 101.6
    assert tools.call("get_index", {"category": "0", "month": "2026-08",
                                    "household": "Muharraq Governorate"})["status"] == "not_available"
    assert tools.call("get_index", {"category": "0", "month": "2009-12"})["status"] == "not_available"
    assert tools.call("get_index", {"category": "0", "month": "last month"})["status"] == "bad_input"
    assert tools.call("get_index", {"category": "0", "date": "2026-08"})["status"] == "bad_input"
    assert tools.call("no_such_tool", {})["status"] == "bad_input"


def test_tools_return_plain_json_with_caution(tools):
    import json
    from src.pipeline.tools import TOOL_DECLARATIONS
    for decl in TOOL_DECLARATIONS:
        assert decl["name"] in tools._tools
    r = tools.call("get_change", {"category": "07", "month": "2023-01", "measure": "yoy", "household": "Non-Bahraini"})
    assert r["status"] == "ok" and "caution" in r
    for name, args in [("rank_categories", {"month": "2026-08", "measure": "yoy"}),
                       ("get_priorities", {"month": "2026-08"}), ("get_contributions", {"month": "2026-08"}),
                       ("compare_households", {"category": "11", "month": "2026-08"}),
                       ("get_series", {"category": "0", "start_month": "2025-01", "end_month": "2025-12"}),
                       ("list_categories", {"level": 1}), ("data_coverage", {})]:
        out = tools.call(name, args)
        assert out["status"] == "ok", (name, out)
        json.dumps(out, allow_nan=False)


def test_series_colours_never_cycle():
    import ast
    src = (config.REPO_ROOT / "src" / "dashboard" / "page.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    values = {t.id: n.value for n in tree.body if isinstance(n, ast.Assign) for t in n.targets
              if isinstance(t, ast.Name) and t.id in ("SERIES", "MAX_CATEGORIES")}
    assert len(ast.literal_eval(values["SERIES"])) >= ast.literal_eval(values["MAX_CATEGORIES"])


def test_series_colours_are_clearly_different():
    """No two line colours may look alike (CIE76 colour difference of at least 30)."""
    import ast
    import itertools
    import math
    src = (config.REPO_ROOT / "src" / "dashboard" / "page.py").read_text(encoding="utf-8")
    series = next(ast.literal_eval(n.value) for n in ast.parse(src).body if isinstance(n, ast.Assign)
                  and any(isinstance(t, ast.Name) and t.id == "SERIES" for t in n.targets))

    def lab(hex_colour):
        rgb = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = [((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92 for c in rgb]
        x = (r * .4124 + g * .3576 + b * .1805) / .95047
        y = r * .2126 + g * .7152 + b * .0722
        z = (r * .0193 + g * .1192 + b * .9505) / 1.08883
        f = [v ** (1 / 3) if v > 0.008856 else 7.787 * v + 16 / 116 for v in (x, y, z)]
        return 116 * f[1] - 16, 500 * (f[0] - f[1]), 200 * (f[1] - f[2])

    for a, b in itertools.combinations(series, 2):
        assert math.dist(lab(a), lab(b)) >= 30, (a, b)


# ---------------------------------------------------------------- empty selections (bug found in fresh test)
def test_comparison_with_nothing_available_is_empty_not_error(data):
    f = A.Filters(pd.Timestamp("2023-09-01"), pd.Timestamp("2026-08-01"), ["01.1"], "Non-Bahraini", "yoy")
    out = cd.comparison(data.cpi, f)
    assert out.empty and "value" in out.columns
    assert cd.trend(data.cpi, f).empty


def test_labels_record_which_households_have_each_code(data):
    nat_only = data.labels.loc[data.labels["code"] == "01.1", "populations"].item()
    assert "Non-Bahraini" not in nat_only
    assert "Non-Bahraini" in data.labels.loc[data.labels["code"] == "01", "populations"].item()


# ---------------------------------------------------------------- every display responds to filters (F2)
def test_priority_table_follows_category_and_household_filters(data):
    full = A.priority_table(data.cpi, data.weights, "2026-08")
    some = A.priority_table(data.cpi, data.weights, "2026-08", codes=["0", "01", "04.5"])
    assert set(some["code"]) == {"01", "04"}
    # ranks are taken across all 12 divisions, so a flag never changes when rows are hidden
    merged = some.merge(full, on="code", suffixes=("", "_all"))
    assert (merged["flag_rising_fastest"] == merged["flag_rising_fastest_all"]).all()
    bh = A.priority_table(data.cpi, data.weights, "2026-08", population="Bahraini")
    assert bh.set_index("code")["yoy"].round(4).to_dict() != full.set_index("code")["yoy"].round(4).to_dict()


def test_summary_covers_every_selected_category(data, filt):
    out = cd.selection_summary(data.cpi, filt)
    assert list(out["code"]) == ["0", "01", "04.5"]
    assert out.loc[out["code"] == "04.5", "yoy"].item() == pytest.approx(
        A.change(data.cpi, "04.5", "2026-08", "yoy").value)


def test_change_over_period_starts_at_first_month_with_data(data):
    f = A.Filters(pd.Timestamp("2011-01-01"), pd.Timestamp("2026-08-01"), ["0", "01"], "Non-Bahraini", "yoy")
    out = cd.selection_summary(data.cpi, f).set_index("code")
    assert out.loc["0", "range_start"] == "2019-05"           # nationality data start, not Jan 2011
    expected = (A.index_value(data.cpi, "0", "2026-08", "Non-Bahraini")
                / A.index_value(data.cpi, "0", "2019-05", "Non-Bahraini") - 1) * 100
    assert out.loc["0", "over_range"] == pytest.approx(expected)


# ---------------------------------------------------------------- Dataset 2 vs iGA Table 3
def test_table3_crosscheck_finds_the_planted_discrepancy(data):
    d = data.discrepancies
    assert len(d) == 1
    row = d.iloc[0]
    assert (row["code"], row["population"], f"{row['period']:%Y-%m}") == ("07", "Non-Bahraini", "2022-01")
    assert row["difference"] == pytest.approx(40.0, abs=0.01)
    q = data.quality.set_index("check")
    assert q.loc["Dataset 2 matches iGA Table 3 (nationality, overlapping months)", "status"] == "warning"


def test_dashboard_flags_only_selections_that_include_the_discrepancy(data):
    hit = A.Filters(pd.Timestamp("2021-06-01"), pd.Timestamp("2022-06-01"), ["0", "07"], "Non-Bahraini", "yoy")
    miss = A.Filters(pd.Timestamp("2023-06-01"), pd.Timestamp("2026-08-01"), ["0", "07"], "Non-Bahraini", "yoy")
    other = A.Filters(pd.Timestamp("2021-06-01"), pd.Timestamp("2022-06-01"), ["0", "07"], "Bahraini", "yoy")
    assert len(cd.flagged_in_selection(data.discrepancies, hit)) == 1
    assert cd.flagged_in_selection(data.discrepancies, miss).empty
    assert cd.flagged_in_selection(data.discrepancies, other).empty


# ---------------------------------------------------------------- fresh server (Streamlit Cloud)
def test_dataset3_is_fetched_from_a_link_and_checked(tmp_path, monkeypatch):
    from scripts import download_sources
    src = make_all(tmp_path / "src") / config.RAW_FILES["D3"]
    monkeypatch.setattr(config, "RAW_DIR", tmp_path / "server_raw")
    monkeypatch.setattr(config, "D3_DOWNLOAD_URL", src.resolve().as_uri())
    ok, msg = download_sources.ensure_dataset3(verbose=False)
    assert ok and msg == "downloaded" and (tmp_path / "server_raw" / config.RAW_FILES["D3"]).exists()


def test_failed_download_leaves_no_file_and_does_not_crash(tmp_path, monkeypatch):
    from scripts import download_sources
    monkeypatch.setattr(config, "RAW_DIR", tmp_path / "server_raw")
    monkeypatch.setattr(config, "D3_DOWNLOAD_URL", (tmp_path / "missing.xlsx").as_uri())
    ok, msg = download_sources.ensure_dataset3(verbose=False)
    assert not ok and "failed" in msg
    assert not (tmp_path / "server_raw" / config.RAW_FILES["D3"]).exists()


# ---------------------------------------------------------------- plain-language layer (tutor feedback)
def test_sentences_say_what_each_number_means():
    from src.dashboard import explain as E
    mom = A.Figure("mom", 0.2, "0", "All items", "National", "2026-08", "2026-07", 104.2, 104.0, "%", "Dataset 1")
    assert E.sentence(mom, "mom") == "Prices rose 0.2% between July 2026 and August 2026."
    idx = A.Figure("index", 89.0, "04", "Housing", "National", "2026-08", None, 89.0, None, "points", "Dataset 1")
    assert E.sentence(idx, "index") == "Prices in August 2026 were 11.0% lower than in April 2019 (= 100)."
    assert E.direction(-1.1) == ("down", "▼") and E.direction(104.2, "index")[0] == "up"
    assert E.sentence(None, "yoy").startswith("Not available")
    assert E.display_name("Actual Rentals For Housing*") == "Actual Rentals for Housing"
    assert set(E.CHARTS) == {"trend", "comparison", "weights", "contributions", "heatmap", "years"}


def test_findings_follow_the_filters(data):
    from src.dashboard import explain as E
    f = A.Filters(pd.Timestamp("2026-01-01"), pd.Timestamp("2026-08-01"), ["0", "01", "07"], "Non-Bahraini", "mom")
    text = " ".join(E.key_findings(data.cpi, data.weights, f))
    assert "non-Bahraini households" in text and "than the month before" in text and "August 2026" in text


def test_auto_pick_categories(data):
    f = A.Filters(pd.Timestamp("2026-01-01"), pd.Timestamp("2026-08-01"), ["0"], "National", "yoy")
    divisions = sorted(data.labels.loc[data.labels["level"] == 1, "code"])
    rising = cd.auto_pick(data.cpi, data.weights, f, ["0"] + divisions, "Fastest rising", 3)
    values = [A.change(data.cpi, c, "2026-08", "yoy").value for c in rising]
    assert len(rising) == 3 and "0" not in rising and values == sorted(values, reverse=True)
    falling = cd.auto_pick(data.cpi, data.weights, f, divisions, "Fastest falling", 3)
    assert not set(falling) & set(rising)
    share = cd.auto_pick(data.cpi, data.weights, f, divisions, "Largest share of spending", 2)
    w = data.weights.set_index("code")["weight"]
    assert w[share[0]] >= w[share[1]] >= w[[c for c in divisions if c not in share]].max()


def test_priority_reasons_in_plain_words(data):
    from src.dashboard import explain as E
    t = A.priority_table(data.cpi, data.weights, "2026-08")
    reasons = [E.priority_reasons(r, t.attrs["rules"]) for _, r in t.iterrows()]
    assert all(r and r[0].isupper() for r in reasons)
    assert any("fastest rising" in r for r in reasons)


# ---------------------------------------------------------------- inline graphics (header chart, card sparklines)
def test_card_charts_are_standard_charts_with_their_numbers_on_them():
    # Spec of 18 December 2026: bars, columns with a % axis, a line with a % axis and dates; every number on
    # the chart in real pixels (no viewBox, so text never shrinks with the card), at least 11 px; same height.
    import re
    from src.dashboard import visuals as V
    months = list(pd.date_range("2025-09-01", periods=12, freq="MS"))
    sizes = []
    bars = V.level_bars([{"value": 100.0, "text": "100", "lines": ["Base", "(Apr 2019)"], "fill": "#ccc"},
                         {"value": 101.2, "text": "101.2", "lines": ["Aug 2025", "year ago"], "fill": "#99f"},
                         {"value": 104.2, "text": "104.2", "lines": ["Aug 2026", "now"], "fill": "#00f",
                          "strong": True}])
    assert bars.count("<rect") == 3 and all(f">{v}</text>" in bars for v in ("100", "101.2", "104.2"))
    assert ">Base</text>" in bars and ">(Apr 2019)</text>" in bars and ">Aug 2025</text>" in bars
    mom = [0.3, 0.0, 0.5, 0.89, -0.68, 0.0, -0.4, 0.2, 0.1, 0.6, 0.3, 0.2]
    cols = V.change_columns(mom, months)
    assert re.findall(r"<span[^>]*>([^<]+)</span>", cols) == ["−1%", "0%", "+1%"]   # −0.68..+0.89 fits
    letters = re.findall(r">([A-Z])<title>", cols)
    assert "".join(letters) == "SONDJFMAMJJA"
    assert cols.count("class='pl-zero'") == 2 and cols.count("pl-sb up") == 8 and cols.count("pl-sb down") == 2
    assert "0.0% (no change)" in cols                                       # 0.0% months grey, not "rose"
    yoy = [1.0, 1.5, None, 2.0, 2.5, 2.9]
    line = V.trend_line(yoy, months[:6], "#0a0", [{"month": months[0], "text": "Sep 25"},
                                                   {"month": months[3], "text": "Dec 25"}], end_text="+2.9%")
    assert "stroke-dasharray='4 3'" in line and ">+2.9%</text>" in line and ">Sep 25</text>" in line
    assert line.count("class='pl-kseg'") == 3                               # the gap stays a gap
    assert "0%" in re.findall(r"<span[^>]*>([^<]+)</span>", line)
    for svg in (bars, cols, line):
        assert "viewBox" not in svg and "preserveAspectRatio" not in svg
        assert f"height='{V.CARD_H}'" in svg                                # every card chart the same height
        sizes += [float(x) for x in re.findall(r"font-size='([0-9.]+)'", svg)]
        assert "<polygon" not in svg and ">100</text></svg>" not in svg      # no shading, no "100"/"0%" line labels
    assert min(sizes) >= 11
    assert V.nice_ticks([-0.68, 0.89]) == [-1, 0, 1] and V.pct_tick(-0.5) == "−0.5%" and V.pct_tick(0) == "0%"
    change = V.level_bars([{"value": 101.3, "text": "101.3", "lines": ["Sep 2023", "start"], "fill": "#ccc"},
                           {"value": 104.2, "text": "104.2", "lines": ["Aug 2026", "end"], "fill": "#00f"}],
                          change={"text": "+2.9%", "kind": "up"})
    assert ">+2.9%</text>" in change and ">change</text>" in change


def test_card_series_follow_the_period_and_card_4_matches_its_number(data):
    from src.dashboard import chart_data as cd
    for start in ("2025-09", "2023-09", "2019-04"):                      # last 12 months, last 3 years, since April 2019
        for pop in ("National", "Bahraini"):
            f = A.Filters(start=start, end="2026-08", codes=["0"], population=pop)
            k = cd.card_series(data.cpi, f, "0")
            fig = A.summary_figures(data.cpi, f, "0")
            assert k["end"] == (pd.Timestamp("2026-08-01"), fig["index"].value)          # card 1 "now"
            assert k["year_ago"][0] == pd.Timestamp("2025-08-01")                        # card 1 "a year ago"
            assert k["first"][0] >= pd.Timestamp(start) and len(k["mom"]) <= cd.CARD_BARS
            assert round(k["change"], 6) == round(fig["over_range_pct"], 6)              # card 4 = its number
            assert str(k["first"][0])[:7] == fig["range_start"]
            if pop == "Bahraini" and start == "2019-04":
                assert k["first"][0] == pd.Timestamp("2019-05-01")         # starts with the data, not in a blank
    ticks = cd.card_month_ticks(pd.date_range("2023-09-01", "2026-08-01", freq="MS"))
    assert [t["text"] for t in ticks] == ["2024", "2025", "2026"]
    short = cd.card_month_ticks(pd.date_range("2025-09-01", "2026-08-01", freq="MS"))
    assert len(short) <= 4 and short[0]["text"] == "Oct 25"
    src = (config.REPO_ROOT / "src" / "dashboard" / "page.py").read_text(encoding="utf-8")
    assert "pd.Timestamp(start) if start else pd.Timestamp(f.start)" in src       # the line above: first month with data
    assert "word-break: normal; overflow-wrap: normal" in src                    # titles never split inside a word


def test_header_chart_follows_households_and_period(data):
    from src.dashboard import visuals as V
    h = data.cpi[(data.cpi["code"] == "0") & (data.cpi["population"] == "Bahraini")].set_index("period")
    svg = V.hero_chart(h["index"], h["source"].eq("D3-derived"), pd.Timestamp("2024-01-01"), pd.Timestamp("2026-08-01"))
    assert "your period" in svg and f"{h['index'].dropna().iloc[-1]:.1f}" in svg


# ---------------------------------------------------------------- chart axes and wording (checked on the live app)
@pytest.mark.parametrize("start", ["2010-01", "2019-04", "2021-09", "2023-09", "2025-09", "2026-03", "2026-08"])
def test_time_axis_never_labels_a_month_after_the_data(start):
    ticks = cd.month_ticks(start, "2026-08")
    assert ticks and min(ticks) >= pd.Timestamp(start) and max(ticks) <= pd.Timestamp("2026-08-01")
    assert len(ticks) <= 9                                                 # readable in a half-width chart
    src = (config.REPO_ROOT / "src" / "dashboard" / "page.py").read_text(encoding="utf-8")
    assert "tickCount" not in src and "values=ticks" in src


def test_chart_words_match_the_measure_on_screen():
    from src.dashboard import explain as E
    assert "April 2019 level (100)" in E.chart_text("heatmap", "index")[1]
    assert "month before" in E.chart_text("heatmap", "mom")[1]
    assert "a year earlier" in E.chart_text("heatmap", "yoy")[1]
    assert E.chart_text("heatmap", "index")[0] != E.chart_text("heatmap", "yoy")[0]
    assert "April 2019 = 100" in E.chart_text("trend", "index")[1] and "no change" in E.chart_text("trend", "yoy")[1]
    assert E.chart_text("weights") == (E.CHARTS["weights"]["title"], E.CHARTS["weights"]["short"])


def test_end_labels_never_overlap():
    # default view, monthly change: All items and Housing both end at +0.2%
    ys = cd.spread_labels([0.2, 1.8, 0.2, -0.5], [-1, 2, 0], 270)
    px = sorted(y * 270 / 3 for y in ys)
    assert all(b - a >= 15 - 1e-9 for a, b in zip(px, px[1:]))
    assert cd.spread_labels([2.9, 8.2], [0, 9], 270) == [2.9, 8.2]           # far apart: left where they are


def test_comparison_words_match_the_measure():
    from src.dashboard import explain as E
    assert "April 2019 = 100" in E.chart_text("comparison", "index")[1]
    assert "left of zero" not in E.chart_text("comparison", "index")[1]
    assert "month before" in E.chart_text("comparison", "mom")[1]


# ---------------------------------------------------------------- empty and early periods say why (A-Z review)
def test_empty_periods_explain_why_in_plain_words(data):
    from src.dashboard import explain as E
    T = pd.Timestamp
    bh_early = A.Filters(T("2017-01-01"), T("2018-12-01"), ["0", "01"], "Bahraini", "yoy")
    assert "start in May 2019" in E.selection_reason(data.cpi, bh_early)
    bh_2019 = A.Filters(T("2019-01-01"), T("2019-12-01"), ["0", "01"], "Bahraini", "yoy")
    assert "starts in May 2020" in E.selection_reason(data.cpi, bh_2019)
    nat_2010 = A.Filters(T("2010-01-01"), T("2010-12-01"), ["0"], "National", "yoy")
    assert "starts in January 2011" in E.selection_reason(data.cpi, nat_2010)
    assert E.selection_reason(data.cpi, A.Filters(T("2010-01-01"), T("2010-12-01"), ["0"], "National", "index")) is None
    assert E.selection_reason(data.cpi, A.Filters(T("2023-09-01"), T("2026-08-01"), ["0", "01"], "Bahraini", "yoy")) is None


def test_first_months_for_contributions_and_watch_list(data):
    assert cd.contributions_from(data.cpi) == pd.Timestamp("2018-01-01")
    groups = data.labels.loc[data.labels["level"] == 1, "code"].tolist()
    assert cd.first_value_month(data.cpi, "Bahraini", groups, "yoy") == pd.Timestamp("2020-05-01")
    assert cd.first_value_month(data.cpi, "National", ["0"], "mom") == pd.Timestamp("2010-02-01")


def test_three_groups_side_by_side_keeps_detailed_items(data):
    f = A.Filters(pd.Timestamp("2025-01-01"), pd.Timestamp("2026-08-01"), ["01", "01.1"], "National", "yoy")
    t = cd.comparison(data.cpi, f, by_nationality=True).dropna(subset=["value"])
    assert set(t.loc[t["code"] == "01", "group"]) == {"National", "Bahraini", "Non-Bahraini"}
    assert set(t.loc[t["code"] == "01.1", "group"]) == {"National"}         # no household split published


def test_finding_icons_follow_the_number(data):
    from src.dashboard import explain as E
    assert (E._kind(2.0), E._kind(-2.0), E._kind(0.01)) == ("up", "down", "overall")
    f = A.Filters(pd.Timestamp("2025-01-01"), pd.Timestamp("2026-08-01"), ["0", "01", "04", "07"], "National", "yoy")
    for kind, text in E.key_findings_tagged(data.cpi, data.weights, f):
        if "rose" in text and "Nationally" not in text:
            assert kind == "up"
        if "fell the most" in text:
            assert kind == "down"


def test_summary_csv_opens_cleanly_in_excel():
    src = (config.REPO_ROOT / "src" / "dashboard" / "page.py").read_text(encoding="utf-8")
    assert 'encode("utf-8-sig")' in src and "st.info(str(exc))" not in src



# ---------------------------------------------------------------- brief-driven extras (26/11 review)
def test_year_table_uses_the_same_annual_averages_as_the_model_tools(data):
    f = A.Filters(pd.Timestamp("2019-01-01"), pd.Timestamp("2021-12-01"), ["0", "01"], "National", "yoy")
    t = cd.annual_table(data.cpi, f)
    assert t.attrs["years"] == [2019, 2020, 2021] and t.attrs["left_out"] == []
    head = t.set_index("code").loc["0"]
    assert head["2021"] == A.annual_average(data.cpi, "0", 2021)["annual_average"]
    assert head["2021 vs 2020 (%)"] == pytest.approx(A.compare_annual_averages(data.cpi, "0", 2020, 2021)["change_pct"])


def test_year_table_leaves_out_incomplete_years_and_says_so(data):
    f = A.Filters(pd.Timestamp("2025-09-01"), pd.Timestamp("2026-08-01"), ["0"], "National", "yoy")
    t = cd.annual_table(data.cpi, f)
    assert t.attrs["years"] == [2025] and t.attrs["left_out"] == [2026]       # 2026 has only Jan-Aug
    assert "2025 vs 2024 (%)" in t.columns                                   # compares with the year before
    bh = cd.annual_table(data.cpi, A.Filters(pd.Timestamp("2019-01-01"), pd.Timestamp("2021-12-01"), ["0"],
                                             "Bahraini", "yoy"))
    assert bh.attrs["years"] == [2020, 2021] and 2019 in bh.attrs["left_out"]  # Bahraini starts May 2019
    none = cd.annual_table(data.cpi, A.Filters(pd.Timestamp("2026-01-01"), pd.Timestamp("2026-08-01"), ["0"],
                                               "National", "yoy"))
    assert none.empty and none.attrs["left_out"] == [2026]


def test_coverage_is_counted_from_the_data(data):
    c = cd.coverage(data.cpi, data.weights)
    assert c["Rows"].sum() == len(data.cpi) + len(data.weights)
    assert c["Missing values (shown as gaps)"].sum() == int(data.cpi["index"].isna().sum())
    assert "May 2019" in c.loc[c["Dataset"] == "2", "Months"].item()


def test_data_tab_coverage_without_dataset_3(data):
    # Dataset 3 is not committed; when it is missing and cannot be fetched, the Data & sources tab must still draw
    no_d3 = data.cpi[~data.cpi["source"].isin(["D3", "D3-derived"])]
    c = cd.coverage(no_d3, None)
    d3 = c[c["Dataset"].str.startswith("3")]
    assert (d3["Rows"] == 0).all() and d3["Months"].str.startswith(cd.NOT_LOADED).all()
    assert d3["Categories"].str.contains("not loaded|overall index").all()
    assert "Jan 2017" in c.loc[c["Dataset"] == "1", "Months"].item()          # Datasets 1-2 unaffected


def test_limits_of_use_cover_what_the_proposal_says_to_decline():
    from src.dashboard import explain as E
    text = " ".join(E.LIMITS).lower()
    for must in ["forecast", "governorate", "shops", "may 2019", "2010", "our own calculations", "before quoting"]:
        assert must in text, must


def test_sources_record_lists_every_dataset_and_document():
    from scripts.write_sources import render
    out = render()
    assert [d["n"] for d in config.DOCUMENTS] == list(range(4, 11))
    for doc in config.DOCUMENTS:
        assert doc["publisher"] in out and doc["retrieved"][:4] == "2026"
    assert out.count("| 13/10/2026 |") == 2 and "| 10/11/2026 |" in out
    assert out.count(config.PORTAL_TERMS_URL) == 3                  # Datasets 1-2 and the terms section
    assert config.PORTAL_POLICY_URL in out and "uploaded to the MOIC site in 09/2021" in out
    assert config.LICENCE_SET_STATEMENT in out                       # clause 3.3(c), word for word
    for clause in ("| 2 |", "| 3.1 |", "| 3.2 |", "| 3.3(a) |", "| 3.3(b) |", "| 3.3(c) |", "| 3.3(d) |",
                   "| 3.3(e) |", "| 3.4 |", "| 3.5 |", "| 4 |", "| 5 |", "| 6 |"):
        assert clause in out, clause                                   # every clause of the licence, and how
    assert "lloc.gov.bh" in out and "As the tutor advised" in out


def test_the_set_statement_is_shown_word_for_word():
    # Licence v1.1 clause 3.3(c), with the provider's name for <entity name>
    assert config.ATTRIBUTION.startswith(
        "Datasets provided by the Information & eGovernment Authority (iGA) via www.data.gov.bh are governed by "
        "the Bahrain Open Government Data License available at www.nea.gov.bh/Documents/OpenDataLicense.pdf. To the "
        "fullest extent permitted by law, the government is not liable for any damage or loss of any kind caused "
        "directly or indirectly by the use or availability of the datasets or any derived analyses or applications.")
    assert "extracted on 13/10/2026" in config.ATTRIBUTION                # clause 3.3(a)


def test_official_look_light_panel_and_no_emoji_labels():
    import re
    toml = (config.REPO_ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8")   # no tomllib: Python 3.10
    assert re.search(r'^base = "light"', toml, re.M)
    sidebar = toml.split("[theme.sidebar]", 1)[1].split("[", 1)[0]
    assert re.search(r'^backgroundColor = "#ffffff"', sidebar, re.M | re.I)
    src = (config.REPO_ROOT / "src" / "dashboard" / "page.py").read_text(encoding="utf-8")
    body = src.split('CSS = """', 1)[0] + src.split('</style>\n"""', 1)[1]           # code outside the CSS
    labels = re.findall(r'"([^"\n]*)"', body.split("st.set_page_config", 1)[0])
    emoji = re.compile("[\U0001F300-\U0001FAFFℹ⬇⬆]")
    assert not [t for t in labels if emoji.search(t)]                                # ⚠ marks data, so it stays


# ---------------------------------------------------------------- the calculation under each answer (feedback 6 Dec)
def _numbers(text):
    import re
    return [float(x.replace("−", "-")) for x in re.findall(r"−?\d+(?:\.\d+)?", text)]


def test_a_change_is_shown_as_its_formula_with_the_stored_values(tools):
    from src.dashboard import workings as W
    r = tools.call("get_change", {"category": "07", "month": "latest", "measure": "yoy"})
    [line] = W.calculation_lines("get_change", r)
    cur, prev = r["current_index"], r["previous_index"]
    assert f"({W.num(cur)} − {W.num(prev)}) ÷ {W.num(prev)} × 100" in line
    assert abs((cur - prev) / prev * 100 - r["value"]) < 1e-3          # the formula gives the figure shown
    assert "shown as" in line and W.month(r["period"]) in line and W.month(r["compared_with"]) in line
    index = tools.call("get_index", {"category": "07", "month": "latest"})
    assert "no calculation" in W.calculation_lines("get_index", index)[0]


def test_an_average_lists_the_twelve_months_it_used(tools, data):
    from src.dashboard import workings as W
    years = sorted({p.year for p in data.cpi["period"]})
    a, b = years[-3], years[-2]                                          # two complete years
    r = tools.call("compare_annual_averages", {"category": "07", "year_a": a, "year_b": b})
    lines = W.calculation_lines("compare_annual_averages", r, data.cpi)
    for y in (a, b):
        [line] = [x for x in lines if x.startswith(f"Average {y} =")]
        values = _numbers(line.split("=", 1)[1].split("÷")[0])
        assert len(values) == 12 and abs(sum(values) / 12 - r[f"average_{y}"]) < 1e-3
    assert lines[-1].startswith("Change = ") and W.signed(r["change_pct"]) in lines[-1]


def test_rankings_contributions_and_the_calculator_show_their_working(tools, data):
    from src.dashboard import workings as W
    rank = tools.call("rank_categories", {"month": "latest", "measure": "yoy"})
    lines = W.calculation_lines("rank_categories", rank)
    assert lines[0].startswith("Each category:") and len(lines) == 1 + min(W.TOP, len(rank["ranking"]))
    if data.weights is not None:
        contrib = tools.call("get_contributions", {"month": "latest"})
        lines = W.calculation_lines("get_contributions", contrib, data.cpi)
        assert lines[0].startswith("Contribution = weight ×") and "points" in lines[1]
        assert lines[-1].startswith("Sum of all contributions")
    calc = {"status": "ok", "operation": "difference", "value": 2.1, "display": "2.1",
            "arguments": {"operation": "difference", "a": 10.0655, "b": 7.9}}
    assert W.calculation_lines("calculate", calc) == ["10.0655 − 7.9 = 2.1"]
    assert W.calculation_lines("get_change", {"status": "not_available"}) == []
    assert W.calculation_lines("search_documents", {"status": "ok"}) == []


def test_the_ask_tab_shows_each_steps_calculation_under_that_step():
    src = (config.REPO_ROOT / "src" / "dashboard" / "ask.py").read_text(encoding="utf-8")
    assert "workings.calculation_lines(call.name, call.result, cpi)" in src
    assert "expanded=ans.status != DECLINED and (bool(thoughts) or any(lines for _, lines in steps))" in src
    assert "How the numbers were calculated" not in src                    # one place, not two boxes
    assert "_show_answer(ans, data.cpi, turn=n)" in src
    assert "st.code(" not in src                                            # the page's own font, not code
    assert 'st.toggle("Show the data each step returned"' in src           # raw records on request


def test_how_gemini_got_the_answer_comes_before_the_answer_in_order(data, tools):
    # 16 December 2026: the answer shows how Gemini got it, in the order it happened: Gemini's thinking (its own
    # summary), each tool it called with the calculation the tool's code ran, then Gemini writing the answer.
    # Brief F4 still holds: Gemini decides and explains, the code computes every number.
    from src.dashboard import ask
    from src.dashboard import workings as W
    from src.qa.engine import ANSWERED, DECLINED, ERROR, Answer, ToolCall
    change = {"category": "01", "month": "2026-08", "measure": "yoy"}
    calls = [ToolCall("get_change", change, tools.call("get_change", change)),
             ToolCall("search_documents", {"query": "price display"}, {"status": "ok", "passages": [{"id": 1}, {"id": 2}]})]
    steps = [(c, W.calculation_lines(c.name, c.result, data.cpi)) for c in calls]
    thoughts = [{"before_call": 0, "text": "**Planning**\n\nI need the yearly change for food."},
                {"before_call": 2, "text": "The change is known; now <the answer>."}]
    page = ask.process_html(Answer("q", "It rose.", ANSWERED, tool_calls=calls, thoughts=thoughts), steps)
    order = ["<b>Planning</b>", "get_change", "search_documents", "now &lt;the answer&gt;", "Gemini wrote the answer"]
    assert [page.index(x) for x in order] == sorted(page.index(x) for x in order)     # in the order it happened
    assert "× 100 = <b>" in page and "Number check passed" in page          # the formula, its result in bold
    assert "“price display” → 2 passages found" in page and "Computed a % change" in page
    assert page.count(html.escape(calls[0].result["name"])) == 1           # the step names it once, not twice
    plain = ask.process_html(Answer("q", "It rose.", ANSWERED, tool_calls=calls), steps)
    assert "Gemini's thinking" not in plain and "Gemini called" in plain   # an answer without thoughts still shows its steps
    warn = ask.process_html(Answer("q", "x", ANSWERED, tool_calls=calls, unsupported_numbers=["12.5%"]), steps)
    assert "12.5% did not come from the steps above" in warn and "class='s warn'" in warn
    declined = ask.process_html(Answer("q", "x", DECLINED, tool_calls=calls[:1]), steps[:1])
    assert "Gemini declined" in declined and "Number check" not in declined
    assert "wrote the answer" not in ask.process_html(Answer("q", "x", ERROR, tool_calls=calls[:1]), steps[:1])
    assert ask.step_subject("get_index", {}, {"status": "not_available", "message": "No data."}) == \
        "Not available. No data."
    src = (config.REPO_ROOT / "src" / "dashboard" / "ask.py").read_text(encoding="utf-8")
    show = src.split("def _show_answer", 1)[1]
    assert show.index("process_html(ans, steps)") < show.index("st.markdown(safe_markdown(ans.answer))")


def test_the_same_tool_called_for_many_categories_is_one_step_with_a_row_each(data, tools):
    # 17 December 2026: "Which costs went up the most in 2024?" made Gemini call compare_annual_averages for each
    # of the 12 groups; 14 steps, each with 12 monthly values written out, buried the answer.
    from src.dashboard import ask
    from src.dashboard import workings as W
    from src.qa.engine import ANSWERED, Answer, ToolCall
    codes = ["01", "04", "0"]
    calls = [ToolCall("list_categories", {}, tools.call("list_categories", {}))]
    for c in codes:
        a = {"category": c, "year_a": 2023, "year_b": 2024}
        calls.append(ToolCall("compare_annual_averages", a, tools.call("compare_annual_averages", a)))
    steps = [(c, W.calculation_lines(c.name, c.result, data.cpi)) for c in calls]
    assert [len(g) for _, g in ask._groups(steps)] == [1, 3]
    page = ask.process_html(Answer("q", "x", ANSWERED, tool_calls=calls), steps)
    assert page.count("<span class='fn'>compare_annual_averages</span>") == 1 and "× 3" in page
    assert page.count("class='g'") == 3 and "once for each of 3 categories" in page
    assert " ÷ 12 = " not in page and "Average 2023 = " in page and "× 100 = <b>" in page   # short, results in bold
    assert ">1</span>" in page and ">2</span>" in page and ">3</span>" not in page           # 2 steps, then ✓
    two = ask.process_html(Answer("q", "x", ANSWERED, tool_calls=calls[:3]), steps[:3])
    assert "× " not in two.replace("× 100", "") and " ÷ 12 = " in two                       # 2 calls: each shown in full


def test_the_sidebar_is_tidy_and_each_chart_has_its_own_filter():
    # feedback of 6 December 2026: a tidy filter panel, and "add filter to the chart itself"
    src = (config.REPO_ROOT / "src" / "dashboard" / "page.py").read_text(encoding="utf-8")
    sidebar = src.split("def sidebar_filters", 1)[1].split("\ndef ", 1)[0]
    assert "_choice(" not in sidebar and "segmented_control" not in sidebar      # no rows of buttons that wrap
    assert 'sb.radio("Measure"' not in sidebar and "sb.toggle(" not in sidebar   # these moved onto the charts
    for key in ("f_measure", "f_measure_cmp", "f_measure_heat"):
        assert src.count(f'measure_switch("{key}")') == 1
    assert 'st.toggle("Compare all three household groups"' in src
    assert 'return E.display_name(names.get(code, code))' in src                 # names, without COICOP codes


def test_the_page_is_organised_in_tabs_at_the_top():
    # feedback of 6 December 2026: organised for employees; each chart names its type, with no "why" text
    src = (config.REPO_ROOT / "src" / "dashboard" / "page.py").read_text(encoding="utf-8")
    page = src.split("def render_dashboard", 1)[1]
    assert '["Overview", "Ask a question", "Charts", "Spending", "Watch list", "Data & sources"]' in page
    assert page.index("st.tabs(") < page.index("key_numbers(data, f)")          # the tabs come first
    assert "Why this chart" not in src
    from src.dashboard import explain as E
    assert {E.CHARTS[k]["type"].split(" · ")[0] for k in ("trend", "comparison", "heatmap")} == {
        "Line chart", "Bar chart", "Heat map"}


def test_the_moodle_zip_holds_what_the_app_needs_and_refuses_a_different_copy(tmp_path, monkeypatch):
    # feedback of 6 December 2026: the documents (and Dataset 3) go to Moodle, never to GitHub
    import zipfile
    from scripts import package_for_moodle as M
    from src.documents.config import Document
    docs = tmp_path / "data" / "documents"
    for folder in (docs / "raw", docs / "transcribed", docs / "text", tmp_path / "data" / "raw"):
        folder.mkdir(parents=True)
    pdf = docs / "raw" / "a.pdf"
    pdf.write_bytes(b"pdf")
    (docs / "transcribed" / "doc4_p1.txt").write_text("text", encoding="utf-8")
    (docs / "text" / "doc4.jsonl").write_text("{}", encoding="utf-8")
    (docs / "passages.jsonl").write_text("{}", encoding="utf-8")
    d3 = tmp_path / "data" / "raw" / "d3.xlsx"
    d3.write_bytes(b"d3")
    d12 = [tmp_path / "data" / "raw" / "d1.csv", tmp_path / "data" / "raw" / "d2.csv"]
    for p in d12:
        p.write_text("a,b", encoding="utf-8")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "sources.md").write_text("# Sources", encoding="utf-8")
    for name, value in {"ROOT": tmp_path, "RAW_DIR": docs / "raw", "TEXT_DIR": docs / "text",
                        "TRANSCRIBED_DIR": docs / "transcribed", "PASSAGES": docs / "passages.jsonl", "DATASET3": d3,
                        "DATASETS_1_2": d12, "SOURCES": tmp_path / "docs" / "sources.md",
                        "DOCUMENTS": (Document(4, "A", "Doc A", "a.pdf", M._sha256(pdf), "en", "transcribed", (1,),
                                               "2026"),)}.items():
        monkeypatch.setattr(M, name, value)
    monkeypatch.setattr(M.config, "D3_SHA256", M._sha256(d3))
    with zipfile.ZipFile(M.package(tmp_path / "out.zip")) as z:
        assert sorted(z.namelist()) == ["README.txt", "data/documents/passages.jsonl", "data/documents/raw/a.pdf",
                                        "data/documents/text/doc4.jsonl", "data/documents/transcribed/doc4_p1.txt",
                                        "data/raw/d1.csv", "data/raw/d2.csv", "data/raw/d3.xlsx",
                                        "docs/sources.md"]   # deliverable 6.2 complete in one zip
        assert "github.com/Fatema124/IT8413-GenAI-Data-Insights-Project" in z.read("README.txt").decode("utf-8")
    pdf.write_bytes(b"another copy")
    with pytest.raises(SystemExit, match="not the group's copy"):
        M.package(tmp_path / "out2.zip")
    assert not (tmp_path / "out2.zip").exists()
    assert "logs/" in (config.REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
