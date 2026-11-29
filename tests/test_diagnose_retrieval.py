"""The retrieval diagnosis finds expected passages by article or page (scripts/diagnose_retrieval.py)."""
from types import SimpleNamespace

import numpy as np

from scripts import diagnose_retrieval as D


class FakeEmbedder:
    def embed(self, texts):
        return np.array([[1.0, 0.0, 0.0] for _ in texts])


def fake_retriever():
    ids = ["D6-A14-p1", "D9-P8-w1", "D4-A9"]
    vectors = np.array([[0.2, 1.0, 0.0], [0.9, 0.1, 0.0], [0.5, 0.5, 0.0]])
    vectors = vectors / np.linalg.norm(vectors, axis=1, keepdims=True)
    return SimpleNamespace(embedder=FakeEmbedder(), vectors=vectors,
                           passages=[SimpleNamespace(id=i) for i in ids])


def test_article_windows_and_page_windows_are_matched(capsys):
    D.show(fake_retriever(), "question text", "q", {"D6-A14", "D9-P8", "D4-A9"})
    out = capsys.readouterr().out
    assert "D9-P8      rank   1" in out
    assert "D4-A9      rank   2" in out
    assert "D6-A14     rank   3" in out


def test_an_expected_id_missing_from_the_passages_is_reported(capsys):
    D.show(fake_retriever(), "question text", "q", {"D7-A2"})
    assert "not among the passages" in capsys.readouterr().out
