"""Settings for question answering (F4), in one place so every result can be reproduced (F10).

The evaluation compares v1 with v2, and v2 changes exactly one of these
settings (brief 7.5). `as_dict()` is what the app shows and what each answer
record stores, so a logged answer always says which settings produced it.

v3 (a draft for a possible second intervention, not run) changes the prompt only: VERSION "v3" selects
the v3 prompt through PROMPT_VERSIONS; v1 and v2 keep the v1 prompt. Every other setting here is the
same for all three. v3's prompt is the candidate change named by src/qa/prompts.py V3_ASPECT, and an
answer records it ("v3-everyday-words"). The app's settings panel offers v1 and v2 only; v3 is run by
scripts/run_evaluation.py.
"""
from __future__ import annotations

VERSION = "v1"
PROMPT_VERSION = "v1"      # src/qa/prompts.py: the prompt of v1 and v2 (the default)
PROMPT_VERSIONS = {"v1": "v1", "v2": "v1", "v3": "v3"}    # settings version -> prompt version

# Proposal Section 5: Gemini 3.5 Flash-Lite (stable) through the Gemini API, free tier.
MODEL = "gemini-3.5-flash-lite"
MODEL_LABEL = "Gemini 3.5 Flash-Lite"

TEMPERATURE = 0.0          # the same question should get the same answer
MAX_OUTPUT_TOKENS = 1024   # answers are short replies, not reports
MAX_TOOL_ROUNDS = 6        # model -> tools -> model steps before the app gives up
HISTORY_TURNS = 3          # earlier questions and answers sent with a new question (follow-ups, F8)
MAX_QUESTION_CHARS = 500

# A busy model (503) or a per-minute limit (429) is retried after these waits, in seconds.
RETRY_WAITS_S = (3, 10)
RETRY_CODES = (429, 500, 503, 504)

# Name of the key in .streamlit/secrets.toml or the environment.
API_KEY_NAME = "GEMINI_API_KEY"

# The exact sentence the model must use when the sources cannot answer (F7).
# The app detects a refusal by this sentence, so it must not be reworded.
NOT_AVAILABLE_SENTENCE = "This is not available in the sources."


def prompt_version() -> str:
    """The prompt version of the active settings version (VERSION): "v1" for v1 and v2, "v3" for v3."""
    return PROMPT_VERSIONS[VERSION]


def prompt_label() -> str:
    """The prompt an answer records: the prompt version, and for v3 also the change it makes ("v3-refusal-scope")."""
    version = prompt_version()
    if version != "v3":
        return version
    from .prompts import V3_ASPECT        # imported here: src/qa/prompts.py imports this module
    return f"v3-{V3_ASPECT}" if V3_ASPECT else "v3"


def as_dict() -> dict:
    return {"version": VERSION, "model": MODEL, "temperature": TEMPERATURE,
            "max_output_tokens": MAX_OUTPUT_TOKENS, "max_tool_rounds": MAX_TOOL_ROUNDS,
            "history_turns": HISTORY_TURNS, "prompt": prompt_label()}
