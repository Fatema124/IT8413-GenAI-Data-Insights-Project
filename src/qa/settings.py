"""Settings for question answering (F4), in one place so every result can be reproduced (F10).

The evaluation compares v1 with v2, and v2 changes exactly one of these
settings (brief 7.5). `as_dict()` is what the app shows and what each answer
record stores, so a logged answer always says which settings produced it.

v3 (a draft for a possible second intervention, not run) makes one change, named by src/qa/prompts.py
V3_ASPECT: a change to the prompt (V3_ASPECTS: VERSION "v3" selects the v3 prompt through PROMPT_VERSIONS), or
"tool-sources" (V3_OTHER_ASPECTS: the two data tools that returned no source return one, tool_sources()). An
answer records the change ("v3-everyday-words"). v1 and v2 keep the v1 prompt and the tools as measured.

v4 (a draft for a possible third intervention, not run) is v3 with one more change: temperature 1.0 instead
of 0 (TEMPERATURES; tutor feedback of 06/12/2026, and Google's default for Gemini 3 models). It keeps v3's
change, so it can only be run after v3 (brief 7.5: interventions in sequence).

Every other setting here is the same for all versions. The app's settings panel offers v1 and v2 only; v3 and
v4 are run by scripts/run_evaluation.py.
"""
from __future__ import annotations

VERSION = "v1"
PROMPT_VERSION = "v1"      # src/qa/prompts.py: the prompt of v1 and v2 (the default)
PROMPT_VERSIONS = {"v1": "v1", "v2": "v1", "v3": "v3", "v4": "v3"}    # settings version -> prompt version

# Proposal Section 5: Gemini 3.5 Flash-Lite (stable) through the Gemini API, free tier.
MODEL = "gemini-3.5-flash-lite"
MODEL_LABEL = "Gemini 3.5 Flash-Lite"

TEMPERATURE = 0.0          # the same question should get the same answer (v1, v2, v3 and the control and baseline)
TEMPERATURES = {"v4": 1.0}  # v4's one change (draft, not run): Google's default temperature for Gemini 3
MAX_OUTPUT_TOKENS = 1024   # answers are short replies, not reports
# When Gemini thinks before answering, it returns a short summary of that thinking (include_thoughts), which the app shows
# in each answer's steps ("How Gemini got this answer"). Added on 16 December 2026, after the evaluation runs:
# it changes what is shown, not the prompt, the tools, the model or the temperature. The summaries are not
# part of the answer text, so the number check and the scores do not see them.
SHOW_THOUGHTS = True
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
    """The prompt version of the active settings version (VERSION): "v1" for v1 and v2, "v3" for v3 and v4."""
    return PROMPT_VERSIONS[VERSION]


def temperature() -> float:
    """The temperature of the active settings version: 0 for v1 - v3, 1.0 for v4."""
    return TEMPERATURES.get(VERSION, TEMPERATURE)


def tool_sources() -> bool:
    """True when the active version is v3 or v4 and v3's change is "tool-sources": compare_households and
    get_contributions then return the datasets they used, as the other data tools do."""
    from .prompts import V3_ASPECT        # imported here: src/qa/prompts.py imports this module
    return VERSION in ("v3", "v4") and V3_ASPECT == "tool-sources"


def prompt_label() -> str:
    """The prompt an answer records: the prompt version, and for v3 also the change it makes ("v3-refusal-scope")."""
    version = prompt_version()
    if version != "v3":
        return version
    from .prompts import V3_ASPECT        # imported here: src/qa/prompts.py imports this module
    return f"v3-{V3_ASPECT}" if V3_ASPECT else "v3"


def as_dict() -> dict:
    return {"version": VERSION, "model": MODEL, "temperature": temperature(),
            "max_output_tokens": MAX_OUTPUT_TOKENS, "max_tool_rounds": MAX_TOOL_ROUNDS,
            "history_turns": HISTORY_TURNS, "prompt": prompt_label(), "thought_summaries": SHOW_THOUGHTS}
