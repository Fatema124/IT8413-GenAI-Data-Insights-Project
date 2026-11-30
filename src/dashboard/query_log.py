"""Query log (F10): every question asked in the app, saved as one JSON line in logs/queries.jsonl.

    from src.dashboard import query_log
    query_log.write(ans, session="3f2a...", turn=1)     # after each answer (src/dashboard/ask.py)
    records = query_log.read()                          # for evaluation and analysis

Each line is `Answer.to_record()` from src/qa/engine.py (question, answer, status, every tool
call and its result, tokens, response time, model settings, retrieval ranks, time asked) plus:

  * citations - the citation of every document passage the answer drew on, in order;
  * session   - a random id per browser session, so a conversation can be read back in order;
  * turn      - 1 for the first question of the session, 2 for the next, ...

JSON Lines (one complete record per line) can be appended to safely, read by pandas
(`pd.read_json(path, lines=True)`) and loaded into a spreadsheet. The log quotes document text,
which the publishers' terms do not let us republish, so logs/ is git-ignored.

Writing never breaks the app: if the file cannot be written (for example a read-only disk),
`write` returns False and the answer is still shown.
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

from src.pipeline import config

LOG_PATH = config.REPO_ROOT / "logs" / "queries.jsonl"
SEARCH_TOOL = "search_documents"         # src/documents/tool.py: the tool whose results carry citations
_LOCK = threading.Lock()                 # two browser tabs answering at once must not mix their lines


def citations(ans) -> list[str]:
    """Citations of the document passages behind an answer, in order, each once.

    The same rule as retrieved_passages() in src/documents/display.py, kept here without
    Streamlit so the log can be written and tested anywhere.
    """
    seen, out = set(), []
    for call in getattr(ans, "tool_calls", []):
        if call.name == SEARCH_TOOL and call.result.get("status") == "ok":
            for p in call.result.get("passages", []):
                if p.get("id") not in seen:
                    seen.add(p.get("id"))
                    out.append(p.get("citation", ""))
    return out


def record(ans, session: str | None = None, turn: int | None = None) -> dict:
    """The log line for one answer, as a dict."""
    rec = ans.to_record()
    rec["citations"] = citations(ans)
    rec["session"] = session
    rec["turn"] = turn
    return rec


def write(ans, session: str | None = None, turn: int | None = None, path: Path = LOG_PATH) -> bool:
    """Append one answer to the log. True if it was saved."""
    try:
        line = json.dumps(record(ans, session, turn), ensure_ascii=False)
        path.parent.mkdir(parents=True, exist_ok=True)
        with _LOCK, path.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
        return True
    except (OSError, TypeError, ValueError):
        return False


def read(path: Path = LOG_PATH) -> list[dict]:
    """Every record in the log, oldest first. A damaged line is skipped, not fatal."""
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return out


def conversation_jsonl(answers: list, session: str | None = None) -> bytes:
    """This session's answers in the log format, for the "Download this conversation" button.

    Only the current conversation, never the whole file: on the shared online app the file
    also holds other visitors' questions.
    """
    lines = [json.dumps(record(a, session, i), ensure_ascii=False) for i, a in enumerate(answers, 1)]
    return ("\n".join(lines) + ("\n" if lines else "")).encode("utf-8")
