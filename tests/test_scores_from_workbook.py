"""The agreed workbook scores reach the failure analysis unchanged (scripts/scores_from_workbook.py)."""
import csv

import pytest

from scripts import scores_from_workbook as S

HEAD = ("Run", "QID", "Set", "Question", "Answer (as produced)", "Citation (as produced)", "Accuracy",
        "Groundedness", "Refusal behavior", "Completeness", "Input tokens", "Output tokens",
        "Latency (seconds)", "Failure category", "Reasoning")


def sheet_row(run, q, acc, gr, ref, comp, cat="", why=""):
    return (run, q, "", "", "", "", acc, gr, ref, comp, 1, 1, 1.0, cat, why)


SHEET = [HEAD,
         sheet_row("v1", "Q02", "Correct", "Grounded", "Answered an answerable question", "Complete"),
         sheet_row("v1", "Q25", "Incorrect", "Not applicable", "Declined an answerable question", "Not addressed",
                   "Retrieval returned the wrong passage", "No passage returned."),
         sheet_row("v1", "Q09", "Partially correct", "Grounded", "Answered an answerable question", "Partial",
                   "The question was ambiguous", "Two readings."),
         sheet_row("v2", "Q02", "Incorrect", "Not applicable", "Declined an answerable question", "Not addressed",
                   "Retrieval returned the right passage, and the model did not use it", "Art. 4 retrieved."),
         sheet_row("Control", "Q15", "Correct", "Not applicable", "Correct refusal", "Complete")]


def test_labels_become_the_failure_analysis_values():
    s = S.workbook_scores(SHEET, "v1")
    assert s["2"] == {"accuracy": "correct", "groundedness": "grounded", "refusal": "appropriate",
                      "completeness": "complete", "ambiguous": "", "notes": "", "category": ""}
    assert s["25"]["refusal"] == "wrong_refusal" and s["25"]["groundedness"] == "n/a"
    assert s["25"]["category"] == "Retrieval returned the wrong passage" and s["25"]["notes"] == "No passage returned."
    assert s["9"]["accuracy"] == "partial" and s["9"]["ambiguous"] == "yes"


def test_only_the_chosen_run_is_read():
    assert set(S.workbook_scores(SHEET, "v2")) == {"2"}
    assert S.workbook_scores(SHEET, "control")["15"]["refusal"] == "correct_refusal"
    assert S.workbook_scores(SHEET, "baseline") == {}


def test_an_unknown_label_stops_the_copy():
    bad = [HEAD, sheet_row("v1", "Q01", "Mostly right", "Grounded", "Correct refusal", "Complete")]
    with pytest.raises(ValueError, match="row 2: unknown accuracy"):
        S.workbook_scores(bad, "v1")


def test_fill_writes_scores_and_keeps_the_answers(tmp_path):
    path = tmp_path / "v1_scores.csv"
    cols = ["run", "question", "type", "status", "question text", "ground truth", "answer", "passages shown",
            "tokens", "latency_s", "accuracy", "groundedness", "refusal", "completeness", "ambiguous", "notes",
            "category"]
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for q in ("2", "25", "31"):
            w.writerow({c: "" for c in cols} | {"run": "v1", "question": q, "answer": f"answer {q}"})
    filled, unscored = S.fill(path, S.workbook_scores(SHEET, "v1"))
    assert (filled, unscored) == (2, ["31"])
    rows = {r["question"]: r for r in csv.DictReader(open(path, encoding="utf-8-sig"))}
    assert rows["25"]["accuracy"] == "incorrect" and rows["25"]["answer"] == "answer 25"
    assert rows["31"]["accuracy"] == ""


def test_question_numbers_match_the_test_set():
    assert S.qid("Q05") == "5" and S.qid("Q13") == "13" and S.qid("") == ""
    assert S.qid("P08") == S.qid("8") == S.qid("Q13a") == ""            # a check-set id is never a test question


def test_a_check_set_row_never_overwrites_a_test_question():
    sheet = SHEET + [sheet_row("v2", "P02", "Incorrect", "Ungrounded", "Answered an answerable question", "Partial")]
    assert S.workbook_scores(sheet, "v2") == S.workbook_scores(SHEET, "v2")


def test_v3_rows_can_be_copied_but_all_stays_the_four_configurations():
    assert S.ALL == ("control", "baseline", "v1", "v2") and S.RUN_LABEL["v3"] == "v3"
    sheet = SHEET + [sheet_row("v3", "Q02", "Correct", "Grounded", "Answered an answerable question", "Complete")]
    assert set(S.workbook_scores(sheet, "v3")) == {"2"} and S.workbook_scores(SHEET, "v3") == {}
