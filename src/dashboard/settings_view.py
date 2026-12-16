"""Model and settings panel (F10): which model answered, with which settings, and what v1/v2 changes.

The brief asks the app to "show the configuration setting varied between v1 and v2, and
display the model's name and settings used, so that every reported result can be reproduced".

    from src.dashboard import settings_view as SV
    SV.rows("v1", documents_loaded=True)      # the table the panel shows (plain data, tested)
    with SV.using("v2"):                      # answer one question with v2's settings
        ans = qa.ask(question)
    SV.render(documents_loaded=True)          # the Streamlit panel; returns "v1" or "v2"

v1 and v2 differ in exactly one setting, SEARCH_QUESTION_TOO in src/documents/settings.py
(v2 also searches the documents with the user's own question). The settings live in module
variables shared by everyone using the same server, so `using` holds a lock while one
question is answered and then puts the defaults back: one visitor choosing v2 never changes
another visitor's answers.
"""
from __future__ import annotations

import threading
from contextlib import contextmanager

from src.documents import settings as doc_settings
from src.qa import settings as qa_settings

VERSIONS = ("v1", "v2")
DEFAULT_VERSION = "v1"                     # the evaluated app; v2 is the intervention (brief 7.5)
VERSION_TEXT = {"v1": "v1: searches the documents with the model's own search words",
                "v2": "v2: also searches with the user's own question"}
VARIED_SETTING = "SEARCH_QUESTION_TOO"     # the one setting that differs (src/documents/settings.py)
STATE_KEY = "qa_version"
_LOCK = threading.Lock()


def _yes(value) -> str:
    return "on" if value else "off"


def doc_prompt_version() -> str:
    try:
        from src.documents import prompt as doc_prompt
        return doc_prompt.PROMPT_VERSION
    except Exception:                       # documents part not installed: data-only prompt
        return ""


def documents_available() -> bool:
    """True when the document search can run here: passages prepared and fastembed installed.

    The same conditions as load_document_tools() in src/documents/display.py, checked without
    loading the search model. The documents are not in the repository (publisher terms), so
    the online app answers from the data only.
    """
    import importlib.util
    from src.documents.config import TEXT_DIR
    return (TEXT_DIR.parent / "passages.jsonl").exists() and importlib.util.find_spec("fastembed") is not None


def rows(version: str = DEFAULT_VERSION, documents_loaded: bool = True) -> list[dict]:
    """The settings for answers made with `version`, as rows of Setting / Value / What it does."""
    q = qa_settings.as_dict()
    d = doc_settings.as_dict()
    varied = doc_settings.VERSIONS[version][VARIED_SETTING]
    prompt = q["prompt"] + (f" + {doc_prompt_version()}" if documents_loaded and doc_prompt_version() else "")
    out = [
        ("Model", f"{qa_settings.MODEL_LABEL} ({qa_settings.MODEL})", "Writes the answer; the app's tools compute every number"),
        ("Settings version", version, "v1 is the evaluated app; v2 changes the one setting at the bottom"),
        ("Temperature", f"{q['temperature']}", "0 means the same question gets the same answer"),
        ("Longest answer", f"{q['max_output_tokens']:,} tokens", "Answers are short replies, not reports"),
        ("Tool steps per question", f"{q['max_tool_rounds']}", "Rounds of look-ups the model may make before the app stops"),
        ("Earlier questions sent along", f"{q['history_turns']}", "So that a follow-up question works"),
        ("Prompt version", prompt, "The instructions the model is given (src/qa/prompts.py, src/documents/prompt.py)"),
        ("Gemini's thinking shown", "when Gemini thinks" if q["thought_summaries"] else "no",
         "When Gemini thinks before answering, it returns a short summary of its reasoning, shown in the answer's "
         "steps (added after the evaluation; it changes what is shown, not the prompt, tools or temperature)"),
    ]
    if documents_loaded:
        out += [
            ("Search model", d["embedding_model"], "Finds the document passages that match the question"),
            ("Passages per search", f"{d['top_k']}", "How many passages the model is given (top_k)"),
            ("Lowest match score", f"{d['min_score']}", "Passages scoring below this are not passed on"),
            ("Follow the 2026 amendments", _yes(d["follow_amendments"]),
             "With a 2012 article that Law No. 28 of 2026 changed, also give the 2026 text"),
        ]
    out.append(("Also search with your question  ·  v1 off, v2 on", _yes(varied),
                "The one setting varied between v1 and v2"
                + ("" if documents_loaded else " (it only affects document questions; the documents are "
                   "not on this server, so answers here use the data only)")))
    return [{"Setting": s, "Value": v, "What it does": w} for s, v, w in out]


@contextmanager
def using(version: str):
    """Answer with `version`'s settings, then put the defaults back (one question at a time)."""
    if version not in VERSIONS:
        raise ValueError(f"version must be one of {VERSIONS}")
    with _LOCK:
        before = doc_settings.VERSION, qa_settings.VERSION
        doc_settings.use_version(version)
        qa_settings.VERSION = version          # stored with every answer (Answer.settings)
        try:
            yield
        finally:
            doc_settings.use_version(before[0])
            qa_settings.VERSION = before[1]


def render(documents_loaded: bool) -> str:
    """The "Model and settings" panel. Returns the version this visitor chose for their questions."""
    import streamlit as st
    # The radio's own state is updated before the rerun, so the title shows a new choice at once.
    version = st.session_state.get("qa_version_radio") or st.session_state.get(STATE_KEY, DEFAULT_VERSION)
    with st.expander(f"Model and settings: {qa_settings.MODEL_LABEL} · {version}", expanded=False):
        choice = st.radio("Settings for your next questions", VERSIONS, index=VERSIONS.index(version),
                          format_func=VERSION_TEXT.get, key="qa_version_radio", horizontal=True,
                          help="v1 and v2 differ in one setting only, so a result can be reproduced "
                               "with exactly the settings that produced it.")
        st.session_state[STATE_KEY] = choice
        st.dataframe(rows(choice, documents_loaded), hide_index=True)
        st.caption("Every answer also stores the exact settings that produced it, in the query log "
                   "(logs/queries.jsonl) and in the downloadable summary report.")
    return st.session_state[STATE_KEY]
