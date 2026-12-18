"""scripts/run_evaluation.py: which questions a run selects, where it writes and what it refuses
(no model is called).

The split options exist so that a later version can be run on the development questions before its
held-out questions are run once (brief 7.1), and --name keeps a check set from overwriting the final
runs or being counted as one of them."""
import csv
import json
from pathlib import Path

import pytest

from scripts import run_evaluation as E
from src.evaluation.testset import load_items

TEST_SET = E.RESULTS / "test_set.csv"
PHRASING = E.RESULTS / "phrasing_check.csv"


@pytest.fixture(scope="module")
def items():
    return load_items(TEST_SET)


@pytest.fixture
def out_dirs(tmp_path, monkeypatch):
    """Point the script's output folders at a temporary folder."""
    monkeypatch.setattr(E, "OUT", tmp_path / "final")
    monkeypatch.setattr(E, "RESULTS", tmp_path)
    return tmp_path


class FakeEngine:
    """Stands in for the tool: answers every question with `tag` and the question id, no model call."""
    tag = "new"

    def __init__(self, client, version):
        self.version = version

    def ask(self, item, location):
        return {"answer": f"{self.tag} {item.qid if hasattr(item, 'qid') else item.question[:12]}",
                "citations": "", "input_tokens": 1, "output_tokens": 2, "latency_s": 0.1}


def rows_of(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_the_four_configurations_stay_as_run_and_v3_runs_on_its_own():
    assert E.RUNS == ("control", "baseline", "v1", "v2") and E.EXTRA_RUNS == ("v3", "v4")
    assert set(E.RUN_LABEL) == set(E.RUNS + E.EXTRA_RUNS)


def test_the_version_lists_agree_and_the_app_does_not_offer_v3():
    from src.dashboard import settings_view as SV
    from src.documents import settings as doc_settings
    from src.qa import settings as qa_settings
    tool_versions = ("v1", "v2") + E.EXTRA_RUNS
    assert tuple(doc_settings.VERSIONS) == tuple(qa_settings.PROMPT_VERSIONS) == tool_versions
    assert SV.VERSIONS == ("v1", "v2")          # add v3 to the app only once it has been evaluated


def test_split_selects_only_that_part_of_the_test_set(items):
    dev = E.selection(items, "", "development")
    held = E.selection(items, "", "held-out")
    assert len(dev) == 16 and len(held) == 15 and not dev & held and dev | held == set(items)
    assert all(items[q].split == "development" for q in dev)
    assert E.selection(items, "2,4,6,8,10,21,25,30", "all") == {"2", "4", "6", "8", "10", "21", "25", "30"}
    assert E.selection(items, "2,4", "development") == {"2", "4"}
    assert E.selection(items, "", "all") is None
    for only in ("1,2", "1,3"):                                       # a held-out id with --split development
        with pytest.raises(SystemExit, match="not development questions: 1"):
            E.selection(items, only, "development")


@pytest.mark.parametrize("only", ["13a", "99", "Q04", "4,P08", "0"])
def test_an_unknown_question_id_stops_the_run(items, only):
    with pytest.raises(SystemExit, match="not in the question file"):
        E.selection(items, only, "all")


def test_check_set_ids_are_its_own():
    check = load_items(PHRASING)
    assert E.selection(check, "P08,P13", "all") == {"P08", "P13"}
    with pytest.raises(SystemExit):
        E.selection(check, "8", "all")


def test_output_names_that_are_allowed():
    assert E.output_name("v3", "", TEST_SET) is None                    # the run's own files
    assert E.output_name("v2", "v2-phrasing", PHRASING) == "v2-phrasing"
    assert E.output_name("v3", "v3-phrasing", PHRASING) == "v3-phrasing"
    assert E.output_name("v2", "v2-phrasing-2", PHRASING) == "v2-phrasing-2"


@pytest.mark.parametrize("run,name,testset", [
    ("v3", "", PHRASING),               # another question file needs its own name
    ("v2", "v2", PHRASING), ("v1", "v1", TEST_SET),
    ("v3", "v2", TEST_SET),             # another configuration's files
    ("all", "x", TEST_SET), ("all", "v1-x", TEST_SET),
    ("v2", "v3-phrasing", PHRASING),    # two configurations in one file
    ("v1", "V1-phrasing", PHRASING), ("v2", "V2", TEST_SET),   # case-insensitive file systems
    ("v1", "../final/v1", TEST_SET), ("v1", "v1-a/b", TEST_SET), ("v1", "v1-a\\b", TEST_SET),
    ("v1", "v1-", TEST_SET), ("v1", "v1--x", TEST_SET), ("v1", "v1-x.csv", TEST_SET),
    ("v1", "v1-dev", TEST_SET), ("v2", "v2-dev", PHRASING),   # scored development runs
    ("v1", "v1-again", TEST_SET), ("v2", "v2-phrasing", TEST_SET),   # the test set writes only its own files
])
def test_output_names_that_could_overwrite_or_mix_runs_are_refused(run, name, testset):
    with pytest.raises(SystemExit):
        E.output_name(run, name, Path(testset))


@pytest.fixture
def v3_chosen(monkeypatch):
    """As if step 3 of docs/question_answering.md had chosen one of the two v3 changes."""
    from src.qa import prompts
    monkeypatch.setattr(prompts, "V3_ASPECT", "everyday-words")


def test_v3_is_refused_until_one_change_is_chosen(items, out_dirs):
    from src.qa import prompts
    assert prompts.V3_ASPECT is None
    dev = E.selection(items, "", "development")
    for plan in [(items, dev, None, TEST_SET, "development"),
                 (load_items(PHRASING), None, "v3-phrasing", PHRASING, "all")]:
        chosen_items, chosen, out, testset, split = plan
        with pytest.raises(SystemExit, match="v3 has no prompt yet"):
            E.check_plan("v3", chosen_items, chosen, out, testset, split, False)


def test_v3_runs_its_development_questions_before_its_held_out_ones(items, out_dirs, monkeypatch, v3_chosen):
    monkeypatch.setattr(E, "Tool", FakeEngine)
    dev, held = E.selection(items, "", "development"), E.selection(items, "", "held-out")
    with pytest.raises(SystemExit, match="two steps"):
        E.check_plan("v3", items, None, None, TEST_SET, "all", False)
    with pytest.raises(SystemExit, match="separate steps"):
        E.check_plan("v3", items, set(items), None, TEST_SET, "all", False)           # --only with every id
    with pytest.raises(SystemExit, match="have no answer yet"):
        E.check_plan("v3", items, held, None, TEST_SET, "held-out", False)            # held-out first
    E.check_plan("v3", items, dev, None, TEST_SET, "development", False)
    E.run("v3", None, items, {q: "" for q in items}, dev - {"2"})
    with pytest.raises(SystemExit, match="2 have no answer yet"):
        E.check_plan("v3", items, held, None, TEST_SET, "held-out", False)            # one still missing
    E.run("v3", None, items, {q: "" for q in items}, {"2"})
    E.check_plan("v3", items, held, None, TEST_SET, "held-out", False)                # now allowed
    E.check_plan("v3", load_items(PHRASING), None, "v3-phrasing", PHRASING, "all", False)


def test_a_run_error_is_not_an_answer_for_the_v3_order(items, out_dirs, monkeypatch, v3_chosen):
    class Failing(FakeEngine):
        def ask(self, item, location):
            if item.question == items["4"].question:
                raise RuntimeError("quota")
            return super().ask(item, location)
    monkeypatch.setattr(E, "Tool", Failing)
    dev, held = E.selection(items, "", "development"), E.selection(items, "", "held-out")
    E.run("v3", None, items, {q: "" for q in items}, dev)
    assert E.answered(out_dirs / "final" / "v3.jsonl") == dev                          # the error is recorded
    assert E.answered(out_dirs / "final" / "v3.jsonl", ok_only=True) == dev - {"4"}
    with pytest.raises(SystemExit, match="4 have no answer yet"):
        E.check_plan("v3", items, held, None, TEST_SET, "held-out", False)


def test_a_named_file_is_never_overwritten_by_another_question_file(out_dirs, monkeypatch):
    monkeypatch.setattr(E, "Tool", FakeEngine)
    check = load_items(PHRASING)
    E.run("v2", None, check, {q: "" for q in check}, None, "v2-phrasing")
    E.check_plan("v2", check, None, "v2-phrasing", PHRASING, "all", False)            # the same file again
    other = {q: it for q, it in check.items() if q != "P08"}
    with pytest.raises(SystemExit, match="not in this file"):
        E.check_plan("v2", other, None, "v2-phrasing", PHRASING, "all", False)


def test_a_held_out_question_is_not_run_twice_by_accident(items, out_dirs, monkeypatch):
    monkeypatch.setattr(E, "Tool", FakeEngine)
    dev, held = E.selection(items, "", "development"), E.selection(items, "", "held-out")
    E.run("v1", None, items, {q: "" for q in items}, dev)
    E.check_plan("v1", items, held, None, TEST_SET, "held-out", False)            # held-out not run yet
    E.run("v1", None, items, {q: "" for q in items}, held)
    for chosen, split in [(held, "held-out"), (None, "all"), ({"1"}, "all")]:
        with pytest.raises(SystemExit, match="held-out question"):
            E.check_plan("v1", items, chosen, None, TEST_SET, split, False)
        with pytest.raises(SystemExit, match="held-out question"):
            E.check_plan("all", items, chosen, None, TEST_SET, split, False)
    E.check_plan("v1", items, held, None, TEST_SET, "held-out", True)              # only when asked for
    E.check_plan("v1", items, {"2", "4"}, None, TEST_SET, "all", False)            # development re-runs: fine
    E.run("v2", None, items, {q: "" for q in items}, dev)
    E.check_plan("v2", items, held, None, TEST_SET, "held-out", False)             # another configuration


def test_a_re_run_needs_the_full_run_it_adds_to(items, out_dirs, monkeypatch):
    monkeypatch.setattr(E, "Tool", FakeEngine)
    for run in ("v2", "all"):
        with pytest.raises(SystemExit, match="v1.jsonl is missing|v2.jsonl is missing|control.jsonl is missing"):
            E.check_plan(run, items, {"2", "4"}, None, TEST_SET, "all", False)
    E.check_plan("v2", items, None, None, TEST_SET, "all", False)                  # a full run needs nothing
    E.run("v2", None, items, {q: "" for q in items}, None)
    E.check_plan("v2", items, {"2", "4"}, None, TEST_SET, "all", False)


def test_a_named_run_never_holds_held_out_questions(items, out_dirs):
    copy = out_dirs / "my_copy_of_the_test_set.csv"
    with pytest.raises(SystemExit, match="may not hold held-out questions"):
        E.check_plan("v2", items, None, "v2-copy", copy, "all", False)
    E.check_plan("v2", items, E.selection(items, "", "development"), "v2-copy", copy, "development", False)


def test_the_documents_are_checked_before_any_model_call(tmp_path, monkeypatch):
    from src.documents import config as doc_config
    from src.documents import passages as doc_passages
    monkeypatch.setattr(doc_config, "TEXT_DIR", tmp_path / "text")
    monkeypatch.setattr(doc_passages, "PASSAGES_FILE", tmp_path / "passages.jsonl")
    assert E.documents_missing("control") == []                                    # the control reads none
    assert len(E.documents_missing("all")) == 8 and len(E.documents_missing("v2")) == 8
    (tmp_path / "text").mkdir()
    for d in doc_config.DOCUMENTS:
        (tmp_path / "text" / f"doc{d.id}.jsonl").write_text("{}\n", encoding="utf-8")
    assert E.documents_missing("baseline") == ["data/documents/passages.jsonl"]
    (tmp_path / "passages.jsonl").write_text("{}\n", encoding="utf-8")
    assert E.documents_missing("all") == [] and E.documents_missing("v3") == []


def test_a_re_run_replaces_only_the_chosen_rows(items, out_dirs, monkeypatch):
    monkeypatch.setattr(E, "Tool", FakeEngine)
    locations = {q: "" for q in items}
    monkeypatch.setattr(FakeEngine, "tag", "old")
    E.run("v2", None, items, locations, None)
    monkeypatch.setattr(FakeEngine, "tag", "new")
    E.run("v2", None, items, locations, {"4", "6"})
    rows = rows_of(out_dirs / "final" / "v2.jsonl")
    assert [r["question"] for r in rows] == list(items)                          # every question, in order
    assert {r["question"] for r in rows if r["record"]["answer"].startswith("new")} == {"4", "6"}
    assert {r["run"] for r in rows} == {"v2"}
    with open(out_dirs / "final" / "v2.csv", encoding="utf-8-sig", newline="") as fh:
        table = list(csv.DictReader(fh))
    assert len(table) == 31 and {r["Run"] for r in table} == {"v2"} and table[3]["QID"] == "Q04"
    with open(out_dirs / "v2_scores.csv", encoding="utf-8-sig", newline="") as fh:
        scores = list(csv.DictReader(fh))
    assert len(scores) == 31 and all(r["accuracy"] == "" for r in scores)        # scores are copied back later


def test_a_named_run_writes_its_own_files_and_labels_its_rows(out_dirs, monkeypatch):
    monkeypatch.setattr(E, "Tool", FakeEngine)
    check = load_items(PHRASING)
    E.run("v2", None, check, {q: "" for q in check}, None, "v2-phrasing")
    final = out_dirs / "final"
    assert sorted(p.name for p in final.iterdir()) == ["v2-phrasing.csv", "v2-phrasing.jsonl"]
    assert (out_dirs / "v2-phrasing_scores.csv").exists() and not (out_dirs / "v2_scores.csv").exists()
    with open(final / "v2-phrasing.csv", encoding="utf-8-sig", newline="") as fh:
        table = list(csv.DictReader(fh))
    assert {r["Run"] for r in table} == {"v2-phrasing"}            # never counted as v2 in the workbook
    assert [r["QID"] for r in table] == ["P08", "P10", "P13", "P16", "P19", "P21", "P23", "P26", "P28", "P30"]
    assert {r["run"] for r in rows_of(final / "v2-phrasing.jsonl")} == {"v2-phrasing"}


def test_question_labels():
    assert (E.qid_label("5"), E.qid_label("13a"), E.qid_label("P08")) == ("Q05", "Q13", "P08")


# ---------------------------------------------------------------- the v4 draft and the "tool-sources" candidate
def test_v1_and_v2_keep_temperature_0_and_the_tools_as_measured(monkeypatch):
    # the evaluated versions must give the results they were measured with (brief 7.5: reproducible)
    from src.qa import prompts
    from src.qa import settings as qs
    for aspect in (None, "tool-sources", "everyday-words"):
        monkeypatch.setattr(prompts, "V3_ASPECT", aspect)
        for version in ("v1", "v2"):
            monkeypatch.setattr(qs, "VERSION", version)
            assert qs.temperature() == 0.0 and qs.tool_sources() is False and qs.prompt_label() == "v1"
            assert qs.as_dict()["temperature"] == 0.0
    assert qs.TEMPERATURE == 0.0 and qs.TEMPERATURES == {"v4": 1.0}


def test_v4_is_v3_with_temperature_1_only(monkeypatch):
    from src.qa import prompts
    from src.qa import settings as qs
    monkeypatch.setattr(prompts, "V3_ASPECT", "tool-sources")
    monkeypatch.setattr(qs, "VERSION", "v3")
    v3 = qs.as_dict()
    monkeypatch.setattr(qs, "VERSION", "v4")
    v4 = qs.as_dict()
    assert {k for k in v3 if v3[k] != v4[k]} == {"version", "temperature"}
    assert (v3["temperature"], v4["temperature"]) == (0.0, 1.0) and v4["prompt"] == "v3-tool-sources"
    assert qs.tool_sources() and prompts.system_prompt(qs.prompt_version()) == prompts.SYSTEM_PROMPT


def test_an_unknown_v3_change_is_refused(monkeypatch):
    from src.qa import prompts
    monkeypatch.setattr(prompts, "V3_ASPECT", "a-typo")
    with pytest.raises(ValueError, match="not one of the v3 candidates"):
        prompts.system_prompt("v3")


def test_v4_runs_only_after_v3s_development_questions(items, out_dirs, monkeypatch, v3_chosen):
    monkeypatch.setattr(E, "Tool", FakeEngine)
    dev = E.selection(items, "", "development")
    with pytest.raises(SystemExit, match="v3 comes first"):
        E.check_plan("v4", items, dev, None, TEST_SET, "development", False)
    E.run("v3", None, items, {q: "" for q in items}, dev)
    E.check_plan("v4", items, dev, None, TEST_SET, "development", False)                  # now allowed


def test_v4_is_refused_until_v3s_change_is_chosen(items, out_dirs):
    dev = E.selection(items, "", "development")
    with pytest.raises(SystemExit, match="v3 has no prompt yet"):
        E.check_plan("v4", items, dev, None, TEST_SET, "development", False)


def test_tool_sources_add_the_datasets_to_the_two_tools_that_had_none():
    from src.pipeline.run import build
    from src.pipeline.tools import Toolbox
    data = build()
    if data.weights is None or len(data.weights) == 0:
        pytest.skip("needs Dataset 3 (data/raw/CPI-Tables-_Jan2020-Oct_2023.xlsx) for get_contributions")
    as_measured, with_sources = Toolbox(data), Toolbox(data, sources_everywhere=True)
    for name, args in [("compare_households", {"category": "09", "month": "2026-08"}),
                       ("get_contributions", {"month": "2026-08"})]:
        before, after = as_measured.call(name, args), with_sources.call(name, args)
        assert before["status"] == after["status"] == "ok" and "sources" not in before     # v1 and v2: unchanged
        assert {k: v for k, v in after.items() if k != "sources"} == before                   # nothing else changes
        assert "Dataset 1" in after["sources"]
    assert "Dataset 2" in with_sources.call("compare_households", {"category": "09", "month": "2026-08"})["sources"]
    assert "Table 2.01" in with_sources.call("get_contributions", {"month": "2026-08"})["sources"]
