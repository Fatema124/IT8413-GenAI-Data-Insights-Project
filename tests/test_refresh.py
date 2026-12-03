"""Enhancement 2: the automated refresh of Datasets 1-2 (src/pipeline/refresh.py).

Everything here runs offline on copies of the committed files; the download itself is replaced where needed.
"""
from __future__ import annotations

import json
import random
import urllib.error

import pytest

from scripts import measure_refresh as M
from scripts import refresh_sources as S
from src.pipeline import config
from src.pipeline import refresh as R


@pytest.fixture(scope="module")
def committed():
    return {s: R.our_copy_path(s) for s in ("D1", "D2")}


def _cut(source, folder, end=config.DATA_END):
    header, rows = M.read_rows(R.our_copy_path(source))
    c = M.Columns(header)
    return M.write_rows(folder / f"{source}_cut.csv", header, [r for r in rows if c.period(r) <= end])


def test_the_same_file_is_no_change(committed):
    for s, path in committed.items():
        r = R.check(s, path, ours=path)
        assert r["result"] == R.NO_CHANGE and r["new_rows"] == r["revised"] == r["removed_rows"] == 0


def test_the_september_2026_release_is_found_as_new_data(tmp_path, committed):
    for s, expected in (("D1", 69), ("D2", 26)):
        r = R.check(s, committed[s], ours=_cut(s, tmp_path))
        assert r["result"] == R.NEW_DATA
        assert r["new_rows"] == expected and r["new_months"] == ["2026-09"]
        assert r["new_rows_by_month"] == {"2026-09": expected}
        assert r["revised"] == r["removed_rows"] == r["relabelled"] == r["duplicates"] == 0
        assert r["our_copy"]["rows"] == config.SOURCES[s]["expected_rows"]        # the proposal's working copy


def test_harmless_differences_are_not_changes(tmp_path):
    rng = random.Random(1)
    for s in ("D1", "D2"):
        header, rows = M.read_rows(R.our_copy_path(s))
        other = M.write_rows(tmp_path / f"{s}.csv", header, M.harmless(header, rows, rng), sep=";", bom=False,
                             crlf=True)
        r = R.check(s, other)
        assert r["result"] == R.NO_CHANGE, r


def test_every_planted_change_is_found_and_nothing_else():
    rows = M.measure()
    assert rows and all(r["missed"] == 0 and r["false_alarms"] == 0 for r in rows), \
        [r for r in rows if r["missed"] or r["false_alarms"]]
    assert all(r["result"] == r["expected_result"] for r in rows)
    s = M.summary(rows)
    assert s["found"] == s["planted"] > 0 and s["cases_right"] == s["cases"] == 10


def test_revisions_say_whether_the_working_copy_and_the_shown_number_change(tmp_path):
    header, rows = M.read_rows(R.our_copy_path("D2"))
    c = M.Columns(header)
    inside = next(i for i, r in enumerate(rows) if c.period(r) == "2021-03" and r[c.code] == "06")
    after = next(i for i, r in enumerate(rows) if c.period(r) == "2026-09" and r[c.code] == "07")
    rows[inside][c.value] = str(round(float(rows[inside][c.value]) + 0.02, 6))     # shown value may not change
    rows[after][c.value] = str(round(float(rows[after][c.value]) + 1.0, 6))
    r = R.check("D2", M.write_rows(tmp_path / "d2.csv", header, rows))
    assert r["result"] == R.ATTENTION and r["revised"] == 2 and r["revised_in_working_copy"] == 1
    listed = {x["period"]: x for x in r["lists"]["revised"]}
    assert listed["2021-03"]["in_working_copy"] is True and listed["2026-09"]["in_working_copy"] is False
    assert listed["2026-09"]["shown_changes"] is True and abs(listed["2026-09"]["difference"] - 1.0) < 1e-9
    assert "1 of them are inside the working copy" in " ".join(R.advice({"data_end": config.DATA_END,
                                                                       "datasets": [r]}))


def test_files_the_pipeline_cannot_use_fail_without_comparing(tmp_path, committed):
    page = tmp_path / "page.csv"
    page.write_text("<html><body>Service unavailable</body></html>", encoding="utf-8")
    r = R.check("D1", page)
    assert r["result"] == R.FAILED and r["pipeline_reads_it"] is False and "new_rows" not in r
    header, rows = M.read_rows(committed["D1"])
    header[M.Columns(header).value] = "Amount"
    r = R.check("D1", M.write_rows(tmp_path / "renamed.csv", header, rows))
    assert r["result"] == R.FAILED and "cannot read" in r["error"]
    assert S.main(["--file", f"D1={page}", "--out", str(tmp_path / "out")]) == 1      # the run shows as failed


def test_a_download_that_fails_is_reported_not_raised(monkeypatch, tmp_path):
    calls = []

    def refuse(url, timeout):
        calls.append(url)
        raise urllib.error.URLError("network unreachable")

    monkeypatch.setattr(R, "_get", refuse)
    monkeypatch.setattr(R.time, "sleep", lambda s: None)
    dl = R.download("D1")
    assert dl.data is None and "network unreachable" in dl.error
    assert len(calls) == 2 * R.ATTEMPTS                                  # both addresses, each tried twice
    assert R.portal_info("D1") == {}
    report = R.run(("D1",), save_dir=tmp_path)
    assert report["result"] == R.FAILED and report["datasets"][0]["attempts"]
    assert "could not be reached" in R.markdown(report)
    assert not any(tmp_path.iterdir())                                   # nothing saved


def test_a_reply_that_is_not_a_csv_is_not_taken_for_data(monkeypatch, tmp_path, committed):
    assert not R._looks_like_csv(b"<!DOCTYPE html><html>")
    assert not R._looks_like_csv(b'{"error_code": "ODSQLError"}')
    assert R._looks_like_csv(b"\xef\xbb\xbfN,Year,Month\n1,2017,01 January")
    replies = iter([b"<html>busy</html>", committed["D1"].read_bytes()])
    monkeypatch.setattr(R, "_get", lambda url, timeout: next(replies) if "exports" in url or "download" in url
                        else b"{}")
    monkeypatch.setattr(R.time, "sleep", lambda s: None)
    report = R.run(("D1",), save_dir=tmp_path)
    r = report["datasets"][0]
    assert r["result"] == R.NO_CHANGE and r["saved_as"].endswith(config.RAW_FILES["D1"])
    assert (tmp_path / r["saved_as"].split("/")[-1]).read_bytes() == committed["D1"].read_bytes()


def test_the_portal_addresses_and_its_description():
    for s, ds in R.DATASET_IDS.items():
        assert ds in config.SOURCES[s]["url"]
        urls = R.export_urls(s)
        assert urls[0].startswith(f"{R.PORTAL}/api/explore/v2.1/catalog/datasets/{ds}/exports/csv")
        assert "delimiter=%2C" in urls[0] and "use_labels=true" in urls[0] and ds in urls[1]
    meta = {"metas": {"default": {"records_count": 8142, "modified": "2026-11-20T09:00:00+00:00", "title": "x"}}}
    import src.pipeline.refresh as mod
    old = mod._get
    try:
        mod._get = lambda url, timeout: json.dumps(meta).encode()
        assert R.portal_info("D1") == {"records_count": 8142, "modified": "2026-11-20T09:00:00+00:00"}
    finally:
        mod._get = old


def test_the_report_in_markdown_and_json(tmp_path):
    rng = random.Random(M.SEED)
    files = {}
    for s in ("D1", "D2"):
        header, rows = M.read_rows(R.our_copy_path(s))
        h, r, _ = M.plant(s, header, rows, rng)
        files[s] = M.write_rows(tmp_path / f"{s}.csv", h, r)
    report = R.run(files=files)
    md, js = R.save(report, tmp_path / "out")
    text = md.read_text(encoding="utf-8")
    assert "**Result: check needed.**" in text and "## What to do" in text
    assert "## Dataset 1: revised values" in text and "Oct 2026: 69" in text and "Oct 2026: 26" in text
    assert "Notes / none" in text                                        # the column as published
    assert f"refresh-fingerprint: {report['fingerprint']}" in text
    assert config.ATTRIBUTION in text                                    # licence clause 3.3(c)
    again = json.loads(js.read_text(encoding="utf-8"))
    assert again["result"] == R.ATTENTION and again["datasets"][0]["revised"] == 6
    assert R._cell("Accomodation Services**") == r"Accomodation Services\*\*"
    assert R.run(files=files)["fingerprint"] == report["fingerprint"]   # same files, same fingerprint


def test_the_script_gives_github_its_summary_and_outputs(tmp_path, monkeypatch, committed):
    out, summary = tmp_path / "output.txt", tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    assert S.main(["--file", f"D1={committed['D1']}", "--github", "--out", str(tmp_path / "a")]) == 0
    assert "changed=false" in out.read_text() and "# Data refresh report" in summary.read_text(encoding="utf-8")
    out.write_text("")
    header, rows = M.read_rows(committed["D2"])
    planted = M.write_rows(tmp_path / "d2.csv", header, rows + [rows[-1]])          # one repeated row
    assert S.main(["--file", f"D2={planted}", "--github", "--out", str(tmp_path / "b")]) == 0
    outputs = dict(line.split("=", 1) for line in out.read_text().splitlines())
    assert outputs["changed"] == "true" and outputs["result"] == R.ATTENTION
    assert outputs["report"].endswith(".md") and len(outputs["fingerprint"]) == 16
    with pytest.raises(SystemExit):
        S.main(["--file", "D9=x.csv"])


def test_the_weekly_workflow():
    wf = (config.REPO_ROOT / ".github" / "workflows" / "refresh-sources.yml").read_text(encoding="utf-8")
    assert "schedule:" in wf and "cron: \"41 4 * * 1\"" in wf and "workflow_dispatch" in wf
    assert "contents: read" in wf and "issues: write" in wf
    assert "python -m scripts.refresh_sources --github --no-save" in wf
    assert "git push" not in wf and "git commit" not in wf and "contents: write" not in wf     # read-only
    assert "refresh-fingerprint: $FINGERPRINT" in wf                    # one issue entry per published version
    pins = dict(line.split("==") for line in (config.REPO_ROOT / "requirements.txt").read_text().splitlines()
                if line.startswith(("pandas==", "openpyxl==")))
    assert f"pandas=={pins['pandas']}" in wf and f"openpyxl=={pins['openpyxl']}" in wf


def test_downloads_are_not_committed_and_the_working_copy_is_not_touched(tmp_path, committed):
    ignored = (config.REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "data/refresh/" in ignored
    before = {s: p.read_bytes() for s, p in committed.items()}
    R.run(files={"D1": _cut("D1", tmp_path)})
    assert {s: p.read_bytes() for s, p in committed.items()} == before


def test_the_measurement_script_writes_its_results(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "RESULTS", tmp_path / "refresh_measurements.csv")
    assert M.main([]) == 0
    lines = (tmp_path / "refresh_measurements.csv").read_text(encoding="utf-8").splitlines()
    assert lines[0] == ",".join(M.FIELDS) and len(lines) > 20
