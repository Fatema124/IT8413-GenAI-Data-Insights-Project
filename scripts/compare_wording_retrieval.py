"""Did the rewording of 06/12/2026 change what the document search finds? (no model call)

    python -m scripts.compare_wording_retrieval

For each development question with passages to find whose wording changed on or after 06/12/2026
(results/test_set_changes.csv), the search is run with the wording of the final runs and with the
new wording (v2 also searches with the user's question), and the rank and similarity of each passage
that holds the answer are shown. Run it before the re-run of the reworded questions and keep the output
with the results: it shows whether a difference between the old and new answers can come from the
wording itself. It ranks the question text only: v1 searches with the model's own query, which needs a model
call (scripts/diagnose_retrieval.py traces those queries after a run). Only the retriever runs, on the prepared
documents (README step 1b): no Gemini call, no quota. Held-out questions were not reworded, so none is searched.
"""
from __future__ import annotations

import csv
import sys

from src.evaluation.testset import load_items
from src.pipeline import config

RESULTS = config.REPO_ROOT / "results"
SINCE = "2026-12-06"


def reworded(changes: list[dict], items: dict) -> list[tuple[str, str, str]]:
    """(question id, wording before SINCE, current wording) of the reworded development questions that
    have passages to find, in test-set order."""
    before = {}
    for row in changes:                                   # date order: the first change since SINCE wins
        if row["date"] >= SINCE and row["New question"] != "(unchanged)":
            before.setdefault(str(int(row["QID"].lstrip("Q"))), row["Old question"])
    return [(q, before[q], items[q].question) for q in items
            if q in before and items[q].split == "development" and items[q].expected_passages]


def main(argv: list[str]) -> int:
    from scripts.diagnose_retrieval import show
    from src.documents import settings
    from src.documents.retrieve import Retriever
    items = load_items(RESULTS / "test_set.csv")
    with open(RESULTS / "test_set_changes.csv", encoding="utf-8-sig", newline="") as fh:
        changes = list(csv.DictReader(fh))
    r = Retriever.load()
    print(f"Settings: {settings.as_dict()}\n")
    for q, old, new in reworded(changes, items):
        print(f"Q{q} ({items[q].kind})")
        show(r, "wording of the final runs", old, set(items[q].expected_passages))
        show(r, "new wording", new, set(items[q].expected_passages))
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
