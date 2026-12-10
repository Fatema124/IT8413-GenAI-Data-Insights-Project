"""The record of test-set changes matches the test set, the held-out questions are as they were
run, and the everyday-wording check set is built from development questions only. Nothing is run
here: only the question files are read."""
import csv
import hashlib
import json

from src.pipeline import config

RESULTS = config.REPO_ROOT / "results"


def read(name):
    with open(RESULTS / name, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def label(q):
    return f"Q{int(q):02d}"


# SHA-256 of the 15 held-out rows of results/test_set.csv (every column), as at commit 02f2983,
# when every configuration had run them. Held-out questions are run once and never changed (brief 7.1).
HELD_OUT_SHA256 = "bf89f390e2520401775fcc7e5bfccb2ef3f3380c2ccb0a078c7b2b17d01d8dae"
FEEDBACK_06_12 = "Feedback of 06/12/2026 (more formal wording for some test questions)"


def test_the_held_out_rows_are_exactly_as_they_were_run():
    rows = [r for r in read("test_set.csv") if r["split"] == "Held-out"]
    digest = hashlib.sha256(json.dumps(rows, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    assert len(rows) == 15 and digest == HELD_OUT_SHA256


def test_the_change_log_is_in_date_order():
    dates = [r["date"] for r in read("test_set_changes.csv")]
    assert dates == sorted(dates)


def test_every_logged_question_change_matches_the_test_set():
    current = {label(r["question"]): r for r in read("test_set.csv")}
    latest = {}
    for row in read("test_set_changes.csv"):                    # in date order: the last change wins
        if row["New question"] != "(unchanged)":
            latest[row["QID"]] = row["New question"]
    assert latest and all(current[q]["question text"] == text for q, text in latest.items())


def test_held_out_questions_were_never_reworded():
    for row in read("test_set_changes.csv"):
        if row["Set"] == "Held-out":
            assert row["New question"] == "(unchanged)", row["QID"]


def test_the_rewording_of_06_12_2026_changed_the_wording_only():
    current = {label(r["question"]): r for r in read("test_set.csv")}
    rows = [r for r in read("test_set_changes.csv") if r["Reason"].startswith(FEEDBACK_06_12)]
    assert [(r["QID"], r["date"]) for r in rows] == [
        ("Q02", "2026-12-06"), ("Q08", "2026-12-06"), ("Q21", "2026-12-06"), ("Q25", "2026-12-06"),
        ("Q30", "2026-12-06"),
        ("Q06", "2026-12-10"),                                  # adjusted after review (no ground-truth words)
        ("Q04", "2026-12-11"), ("Q10", "2026-12-11")]          # adjusted after the second review (clearer wording)
    for r in rows:
        now = current[r["QID"]]
        assert r["Set"] == now["split"] == "Development" and r["Change"] == "Question reworded (wording only)"
        assert r["New ground truth"] == r["New source location"] == "(unchanged)"
        assert r["Old ground truth"] == now["ground truth"] and r["Old source location"] == now["source location"]
        assert r["Old question"] != r["New question"] == now["question text"]
    words = " ".join(r["question text"] for r in current.values() if r["split"] == "Development")
    assert "month-on-month" not in words and "year-on-year" not in words


def test_reworded_document_questions_do_not_repeat_the_words_of_their_ground_truth():
    """A search also uses the question (v2), so a word taken from the expected answer could help it."""
    current = {label(r["question"]): r for r in read("test_set.csv")}
    for q, words in {"Q04": ("payment",), "Q06": ("within", "request"), "Q25": ("defect",)}.items():
        assert all(w in current[q]["ground truth"].lower() for w in words), q
        assert not any(w in current[q]["question text"].lower() for w in words), q


def test_the_everyday_wording_check_uses_development_questions_and_their_ground_truth():
    test_set = {label(r["question"]): r for r in read("test_set.csv")}
    check = read("phrasing_check.csv")
    assert len(check) == 10 and len({r["question"] for r in check}) == 10
    for r in check:
        src = test_set[r["based on"]]
        assert src["split"] == r["split"] == "Development", r["question"]
        assert r["question"] == "P" + r["based on"][1:]
        assert (r["type"], r["ground truth"], r["source location"]) == \
            (src["type"], src["ground truth"], src["source location"])
        assert r["question text"] != src["question text"]


def test_the_wording_retrieval_check_compares_the_reworded_document_questions():
    from scripts.compare_wording_retrieval import reworded
    from src.evaluation.testset import load_items
    items = load_items(RESULTS / "test_set.csv")
    changes = read("test_set_changes.csv")
    pairs = reworded(changes, items)
    assert [q for q, _, _ in pairs] == ["2", "4", "6", "25"]               # the reworded questions with passages
    assert all(new == items[q].question != old for q, old, new in pairs)
    wording_run = {r["QID"]: r["New question"] for r in changes if r["date"] < "2026-12-06"}
    assert dict((q, old) for q, old, _ in pairs)["25"] == wording_run["Q25"]     # the 30/11 wording that was run
