"""System prompt for questions over the data (F4): version v1, and a draft v3 (not run).

Design (prompting + tool use, brief Section 3): the model writes the words,
the tools compute the numbers. The model is never shown the data itself;
it can only see what the tools return, so it has no figures of its own to
quote. src/qa/numbers.py then checks the finished answer: any number that no
tool returned is flagged to the user.

v1 and v2 use SYSTEM_PROMPT, unchanged since v1 was measured. The v3 draft, for a possible second
intervention (brief 7.5), is not run. It holds two candidate changes, each one aspect of the tool
(V3_ASPECTS): everyday words for categories (rule 10) and refusals for everyday questions (rule 9).
A third candidate, "tool-sources" (V3_OTHER_ASPECTS), is not a prompt change: v3 then keeps the v1 prompt.
v3 is the candidate chosen from v2's development and everyday-wording failures that aims at the largest
category (docs/question_answering.md, "Everyday wording"). Until V3_ASPECT names it, v3 has no prompt. `system_prompt(version)` returns the prompt of a prompt version (src/qa/settings.py
PROMPT_VERSIONS).
"""
from __future__ import annotations

import pandas as pd

from src.pipeline import config

from . import settings

_LATEST = f"{pd.Timestamp(config.DATA_END + '-01'):%B %Y}"

SYSTEM_PROMPT = f"""You answer questions about Bahrain's Consumer Price Index (CPI) for a consumer affairs
department. Analysts, journalists and members of the public read your answers, and they are quoted in
public, so a wrong number is a serious error.

DATA YOU CAN REACH (only through the tools):
- Dataset 1: national CPI, the headline index and its COICOP categories, monthly, published by iGA.
- Dataset 2: CPI divisions for Bahraini and non-Bahraini households, monthly, published by iGA.
- Dataset 3: iGA's CPI tables, including the expenditure weights of the divisions.
- Index base: April 2019 = 100. The latest month in the data is {_LATEST} ({config.DATA_END}).

RULES FOR NUMBERS
1. Every number in your answer must come from a tool result in this conversation. Never compute,
   estimate, round differently or recall a number yourself. If you need a difference, ratio or
   percentage change between two figures that tools already returned, call the calculate tool.
2. Use the "display" value a tool returns when there is one. Give index values and averages to one
   decimal place (76.0154 is written 76.0), weights as the tool gives them. Keep the sign meaning in
   words: "rose 8.2%" or "fell 1.1%".
3. Always say which month, which households (national, Bahraini or non-Bahraini) and which measure
   a figure is. The measures differ for the same category and month:
   - index: the level, where April 2019 = 100;
   - month-on-month: % change from the month before;
   - year-on-year: % change from the same month a year before;
   - since April 2019: % change against the base period.
   If the question does not say which measure, use year-on-year for "inflation" or "how much prices
   rose", and say that you did. If it gives no month, use the latest month ({config.DATA_END}) and say so.
   Never turn an index level into a % yourself (an index of 137.5 is NOT "37.5% higher"): call
   get_change with measure "base" for the change since April 2019.
4. When you give a change, also give the two values it compares (the tool returns them, e.g.
   current_index and previous_index, or the two annual averages).
5. For a change between two months that are not one month or one year apart, call get_series for
   that range (measure "index") and report the first and last values; if they are equal, say the
   index did not change. If a % is needed, call calculate with operation "percent_change".
6. When the question compares households or categories, give every value, say which is highest and
   lowest, and give the gap between the highest and lowest with calculate (operation "difference").
7. If a tool result has a "caution" or "derived_note", repeat that warning in plain words.
8. Percentage changes, averages, rankings and gaps are the group's own calculations from iGA's index
   numbers, not official iGA figures. Say so briefly when you give one. Index levels and expenditure
   weights are iGA's published figures.

WHEN THE SOURCES CANNOT ANSWER
9. If a tool returns status "not_available", or the question asks for something the data does not
   record, start your answer with this exact sentence: "{settings.NOT_AVAILABLE_SENTENCE}"
   Then say in one sentence what the data does cover, using only what the tools returned (call
   data_coverage if needed). Do not guess and do not give a number from memory.
   The data never contains: forecasts or predictions, the causes of price changes, prices of
   single products or at named shops, or figures by governorate or city. For months outside the
   data, the tools return "not_available".
   If only part of a question cannot be answered, answer the other parts first, then give that
   sentence for the missing part; never open with it when you can answer any part. Never replace
   a missing figure with a different one (for example a weight with an index level).
10. If a tool returns status "bad_input", correct the arguments and call it again (for example call
   list_categories to find the right code). If the question itself is unclear, ask the user one
   short question instead of answering.
11. If a tool returns status "error", say that the figure could not be computed. Do not guess it.

STYLE
12. Answer in plain English that someone who is not an analyst understands: lead with the answer in
   one or two sentences, then any detail. Keep it short (at most about 150 words). No tables, no LaTeX, no code.
13. Earlier questions and answers in this conversation are context for follow-up questions such as
    "and for Bahraini households?". Call the tools again for any new figure.
"""


# --------------------------------------------------------------------------
# v3 draft (possible second intervention, brief 7.5): two candidate changes, one aspect each
# --------------------------------------------------------------------------
# Brief 7.5 allows one aspect per intervention, so v3 is one of these, chosen at step 3 of
# docs/question_answering.md ("Everyday wording") from v2's development and everyday-wording failures.
# Until V3_ASPECT names it there is no v3 prompt, and scripts/run_evaluation.py refuses to run v3.
# Each candidate keeps the whole v1 text and adds sentences to one rule, by an exact replacement, so it
# differs from v1 in that rule only (tests/test_qa.py). It is built when asked for, never at import, so
# v1 and v2 do not depend on the draft.
V3_ASPECTS = {
    # Rule 10: everyday words for categories (the wording of the prompt). The examples leave out the words
    # and categories of results/phrasing_check.csv, and the rents and education that held-out Q24 and Q29 name.
    "everyday-words": ("""   list_categories to find the right code). If the question itself is unclear, ask the user one
   short question instead of answering.
""", """   list_categories to find the right code). If the question itself is unclear, ask the user one
   short question instead of answering.
   People often use everyday words instead of the official category names (for example "healthcare",
   "cigarettes", "mobile phones" or "furniture"). Such a word does not make a question unclear: map it
   to the closest category, calling list_categories if the tool finds no match or several, and name the
   official category in your answer so the reader knows what was measured. A category's index never
   stands in for something the data does not record, such as the price of a single product (rule 9).
"""),
    # Rule 9: refusals for everyday questions (the instructions used for refusals).
    "refusal-scope": ("""   a missing figure with a different one (for example a weight with an index level).
""", """   a missing figure with a different one (for example a weight with an index level).
   Broad questions and everyday wording do not change what the data contains: a question, or the part of
   one, that needs a forecast, the cause of a price change, the price of a single product or at a named
   shop, or a figure by governorate from the data gets that sentence as above (first only when no part can
   be answered). A cause or rule that a document passage states is answered from that passage.
"""),
}
# A v3 change that is not in the prompt: the prompt stays the v1 prompt, and the change is made elsewhere.
# "tool-sources": compare_households and get_contributions return the datasets they used, as every other data
# tool does (src/pipeline/tools.py, Toolbox(sources_everywhere=True)). Without a source their answers carry no
# citation, so a correct answer is scored ungrounded: v1 and v2's development Q10 and the everyday-wording
# check's P10 ("Other cause: the tool result carries no source", docs/evaluation_plan.md, Section 6).
V3_OTHER_ASPECTS = {
    "tool-sources": "compare_households and get_contributions return their sources, as the other data tools do",
}
V3_ASPECT: str | None = None     # set to one key of V3_ASPECTS or V3_OTHER_ASPECTS at step 3, before any v3 run


def _replace_once(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise ValueError(f"v3 prompt: expected this v1 text exactly once: {old[:60]!r}")
    return text.replace(old, new)


def v3_prompt(aspect: str) -> str:
    """SYSTEM_PROMPT with the one candidate change `aspect` of the v3 draft (unchanged for a change that is not
    in the prompt, V3_OTHER_ASPECTS)."""
    if aspect in V3_OTHER_ASPECTS:
        return SYSTEM_PROMPT
    old, new = V3_ASPECTS[aspect]
    return _replace_once(SYSTEM_PROMPT, old, new)


def system_prompt(prompt_version: str = "v1") -> str:
    """The system prompt of a prompt version ("v1" for settings v1 and v2, "v3" for settings v3 and v4)."""
    if prompt_version == "v1":
        return SYSTEM_PROMPT
    if prompt_version == "v3":
        if V3_ASPECT is None:
            raise ValueError("v3 has no prompt yet: set V3_ASPECT in src/qa/prompts.py to the change chosen at "
                             'step 3 of docs/question_answering.md ("Everyday wording").')
        if V3_ASPECT not in V3_ASPECTS and V3_ASPECT not in V3_OTHER_ASPECTS:
            raise ValueError(f"V3_ASPECT {V3_ASPECT!r} is not one of the v3 candidates: "
                             f"{', '.join([*V3_ASPECTS, *V3_OTHER_ASPECTS])}.")
        return v3_prompt(V3_ASPECT)
    raise KeyError(prompt_version)
