"""Where did the expected passages rank for the searches the model actually made?
(failure analysis, brief 7.4)

    python -m scripts.diagnose_retrieval v1-dev
    python -m scripts.diagnose_retrieval v2 --testset results/test_set.csv --only 1,2

Before the final evaluation, use it on development runs only. After the final
evaluation it may trace any question of the final runs: it changes nothing in the
tool, so no held-out question is used to tune it (brief 7.1).

For every document search logged in results/<run>.jsonl, the full ranking is
computed again (no cut-off) and the rank and similarity of each expected passage
is shown, plus the same for the question text itself. It shows which setting
kept a needed passage out (top_k or min_score), or whether the model's query
was the problem. Only the retriever runs: no Gemini call.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from src.documents import settings
from src.documents.retrieve import Retriever, _unit
from src.evaluation.dev_documents import BY_ID
from src.evaluation.failures import _covers
from src.evaluation.testset import load_items
from src.pipeline import config

RESULTS = config.REPO_ROOT / "results"


def ranking(r: Retriever, query: str) -> tuple[list[str], np.ndarray]:
    q = _unit(r.embedder.embed([query]))[0]
    scores = r.vectors @ q
    order = np.argsort(-scores)
    return [r.passages[i].id for i in order], scores[order]


def show(r: Retriever, label: str, query: str, expected: set[str]) -> None:
    ids, scores = ranking(r, query)
    print(f"  {label}: \"{query}\"")
    for e in sorted(expected):
        k = next((n for n, pid in enumerate(ids) if _covers(e, pid)), None)
        if k is None:
            print(f"     {e:<10} not among the passages (check the source location)")
            continue
        s = scores[k]
        within = f"in top {settings.TOP_K}" if k < settings.TOP_K else f"rank {k + 1} > top_k {settings.TOP_K}"
        cut = "above" if s >= settings.MIN_SCORE else "BELOW"
        print(f"     {e:<10} rank {k + 1:>3}  score {s:.3f}  ({within}; {cut} min_score {settings.MIN_SCORE})")


def main(argv: list[str]) -> int:
    items, only = BY_ID, None
    if "--testset" in argv:
        i = argv.index("--testset")
        items, argv = load_items(Path(argv[i + 1])), argv[:i] + argv[i + 2:]
    if "--only" in argv:
        i = argv.index("--only")
        only, argv = {q.strip() for q in argv[i + 1].split(",") if q.strip()}, argv[:i] + argv[i + 2:]
    run = argv[0] if argv else "v1-dev"
    r = Retriever.load()
    print(f"Settings: {settings.as_dict()}\n")
    with open(RESULTS / f"{run}.jsonl", encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            item = items[row["question"]]
            if (only and item.qid not in only) or not item.expected_passages:
                continue
            print(f"Q{item.qid} ({item.kind})")
            for s in row["record"].get("retrieval", []):
                show(r, "model's query", s["query"], set(item.expected_passages))
            show(r, "question text", item.question, set(item.expected_passages))
            print()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
