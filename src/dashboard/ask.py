"""The "Ask a question" section of the app (F4).

    from src.dashboard.ask import render_ask
    render_ask(data)                  # data = PreparedData, the same data the dashboard uses

The user types a question, Gemini answers it by calling the data tools, and
the app shows:
  * "How Gemini got this answer", between the question and the answer, in the order it happened: Gemini's
    thinking in its own words (when it thinks: src/qa/settings.py SHOW_THOUGHTS), each tool Gemini
    called with the calculation the tool's code ran (the formula with the real numbers,
    src/dashboard/workings.py), then Gemini writing the answer, with the result of the number check.
    Brief F4: Gemini decides what to calculate and writes the explanation, and code computes every number,
    so the arithmetic is exact and can be checked;
  * the answer, with a warning if it holds a number no tool returned;
  * the model, the time taken and the tokens used (F10);
  * "Model and settings": every setting, and the one that differs between v1 and v2 (F10).

Every answer is also appended to the query log, logs/queries.jsonl (F10, src/dashboard/query_log.py),
and stored in the usage database (enhancement 1, src/dashboard/query_store.py).

Earlier questions stay on screen and are sent with the next question, so a
follow-up such as "and for Bahraini households?" works (F8). "Start a new
conversation" clears them.

The Gemini API key. Each visitor can paste her own free key into the "Gemini API key" box; it is used for
her questions in that browser session only and is never written to the query log, the database, the report
or the screen. Without one, the app uses GEMINI_API_KEY from .streamlit/secrets.toml (or the environment,
or the app's Secrets on Streamlit Community Cloud) if it has one. If neither is there, the dashboard still
works and this section asks for a key.
"""
from __future__ import annotations

import html
import os
import re
import uuid

import streamlit as st

from src.dashboard import query_log, query_store, workings
from src.dashboard import settings_view as SV
from src.qa import settings
from src.documents.display import load_document_tools, show_sources
from src.documents.tool import SEARCH
from src.qa.engine import DECLINED, ERROR, Answer, DataQA, make_client

TURNS_KEY = "qa_turns"
SESSION_KEY = "qa_session"             # random id for this conversation, stored with each log line
# Example questions, worded the way an employee would ask them (feedback of 6 December 2026). None is taken
# from the test set (proposal Section 3), and none names a category and month that a test question asks about.
EXAMPLES = [
    "Are health costs higher than a year ago?",
    "Which costs went up the most in 2024?",
    "Are recreation prices rising faster for Bahraini families or for expats?",
]
DOCUMENT_EXAMPLE = "What are my rights as a consumer?"      # shown only where the documents are loaded
FIRST_PLACEHOLDER = "For example: How much have prices gone up since last year?"
FOLLOW_UP_PLACEHOLDER = "Ask a follow-up, for example: And for expat families?"
TOOL_NAMES = {
    "list_categories": "Looked up the spending categories",
    "data_coverage": "Checked what the data covers",
    "get_index": "Read an index value",
    "get_change": "Computed a % change",
    "get_series": "Read monthly values",
    "get_annual_average": "Computed an annual average",
    "compare_annual_averages": "Compared two annual averages",
    "compare_households": "Compared households",
    "rank_categories": "Ranked the categories",
    "get_weight": "Read an expenditure weight",
    "get_contributions": "Computed contributions to inflation",
    "get_priorities": "Read the monitoring criteria",
    "calculate": "Calculated from the figures above",
}
SEARCH_LABEL = "Searched the documents"          # the document tool (src/documents/tool.py)


# --------------------------------------------------------------------------
# Plain helpers (tested without Streamlit)
# --------------------------------------------------------------------------
USER_KEY = "qa_user_api_key"             # the key a visitor pasted in (her browser session only)
KEY_PAGE = "https://aistudio.google.com/apikey"


def api_key() -> str | None:
    """The app's own key: GEMINI_API_KEY from .streamlit/secrets.toml, else from the environment."""
    try:
        key = st.secrets.get(settings.API_KEY_NAME)
    except Exception:                      # no secrets file at all
        key = None
    key = key or os.environ.get(settings.API_KEY_NAME)
    return str(key).strip() if key and str(key).strip() else None


def active_key(user_key: str | None, app_key: str | None) -> tuple[str | None, str]:
    """The key to use and whose it is: the visitor's own key first, then the app's.

    Returns (key, "yours"), (key, "app") or (None, "none").
    """
    user_key = "".join((user_key or "").split())          # a pasted key may carry spaces or a line break
    if user_key:
        return user_key, "yours"
    if app_key:
        return app_key, "app"
    return None, "none"


def safe_markdown(text: str) -> str:
    """Model text shown as Markdown without Streamlit turning '$' into maths."""
    return (text or "").replace("$", r"\$")


def model_line(ans: Answer) -> str:
    t = ans.tokens or {}
    calls = len(ans.tool_calls)
    parts = [f"{settings.MODEL_LABEL} ({ans.settings.get('model', settings.MODEL)})",
             f"{ans.latency_s:.1f} s",
             f"{t.get('total', 0):,} tokens (prompt {t.get('prompt', 0):,}, answer {t.get('output', 0):,}"
             + (f", thinking {t['thinking']:,}" if t.get("thinking") else "") + ")",
             f"{calls} tool call{'s' if calls != 1 else ''}"]
    return " · ".join(parts)


def call_summary(name: str, result: dict) -> str:
    """One line per tool call: what was done and the main figure it returned."""
    label = TOOL_NAMES.get(name, name)
    status = result.get("status")
    if status != "ok":
        return f"{label}: {status.replace('_', ' ') if status else 'no result'}. {result.get('message', '')}".strip()
    what = " · ".join(workings.month(result[k]) if k == "period" else str(result[k])
                      for k in ("name", "population", "period") if result.get(k))
    figure = result.get("display")
    return f"{label}: {what} → **{figure}**" if figure and what else f"{label}: **{figure}**" if figure else label


# --------------------------------------------------------------------------
# Streamlit section
# --------------------------------------------------------------------------
def _bold_result(text: str) -> str:
    """Bold the result of a formula: the figure after its last "=" (only when a formula comes before it)."""
    i = text.rfind(" = ")
    if i < 0 or not any(op in text[:i] for op in "÷×+−"):
        return text
    m = re.match(r"[^\s,;]+", text[i + 3:])
    if not m:
        return text
    j = i + 3 + m.end()
    return f"{text[:i + 3]}<b>{text[i + 3:j]}</b>{text[j:]}"


def calculation_html(lines: list[str]) -> str:
    """A step's calculation as clean lines in the page's own font: each result in bold, the stored values
    it used in a quieter line below (src/dashboard/workings.py builds the lines from the tool results)."""
    rows = []
    for line in lines:
        main, _, used = line.partition("  [")
        row = _bold_result(html.escape(main))
        if used:
            row += f"<span class='pl-calc-src'>{html.escape(used.rstrip(']'))}</span>"
        rows.append(f"<div>{row}</div>")
    return "<div class='pl-calc'>" + "".join(rows) + "</div>"


def step_subject(name: str, arguments: dict, result: dict) -> str:
    """What one step was about, in plain words: the category, households and month, or the search."""
    result = result if isinstance(result, dict) else {}
    if name == SEARCH:
        found = len(result.get("passages") or []) if result.get("status") == "ok" else 0
        query = str((arguments or {}).get("query") or "").strip()
        return (f"“{query}” → " if query else "") + f"{found} passage{'s' if found != 1 else ''} found"
    if result.get("status") != "ok":
        status = str(result.get("status") or "no result").replace("_", " ")
        return f"{status.capitalize()}. {result.get('message', '')}".strip()
    return " · ".join(workings.month(result[k]) if k in ("period", "month") else str(result[k])
                      for k in ("name", "population", "period", "month", "year") if result.get(k))


def _without_subject(lines: list[str], result: dict) -> list[str]:
    """A single figure's line without the category and households it starts with: the step already names them."""
    if len(lines) != 1 or not isinstance(result, dict):
        return lines
    who = ", ".join(str(result[k]) for k in ("name", "population") if result.get(k))
    for prefix in (f"{who}, {workings.month(result.get('period'))}: ", f"{who}: "):
        if who and lines[0].startswith(prefix):
            rest = lines[0][len(prefix):]
            return [rest[:1].upper() + rest[1:]]
    return lines


GROUP_FROM = 3      # this many calls of one tool in a row are shown as one step, with one row per category


def _groups(steps: list) -> list[tuple[int, list]]:
    """The steps in order, with each run of GROUP_FROM or more calls of the same tool joined into one group.
    Returns (index of the group's first call, [(call, lines), ...]) pairs."""
    out, i = [], 0
    while i < len(steps):
        j = i
        while j < len(steps) and steps[j][0].name == steps[i][0].name:
            j += 1
        if j - i >= GROUP_FROM:
            out.append((i, steps[i:j]))
        else:
            out.extend((k, [steps[k]]) for k in range(i, j))
        i = j
    return out


def _short(lines: list[str], result: dict) -> list[str]:
    """A step's calculation for a row of a group: without the line naming the category (the row names it), and
    each yearly average shortened to its result (the 12 monthly values stay in the data each step returned)."""
    lines = [line for line in _without_subject(lines, result) if not line.endswith(":")]
    averages = [re.sub(r"^(Average \d{4}) = \(.*\) ÷ \d+ = ", r"\1 = ", line) for line in lines
                if line.startswith("Average ")]
    rest = [line for line in lines if not line.startswith("Average ")]
    return ([" · ".join(averages)] if averages else []) + rest


def _group_row(call, lines: list[str]) -> str:
    r = call.result if isinstance(call.result, dict) else {}
    name = r.get("name") or step_subject(call.name, call.arguments, r)
    short = _short(lines, r)
    work = ("<br>".join(_bold_result(html.escape(line)) for line in short) if short else
            f"Result: <b>{html.escape(str(r.get('display')))}</b>" if r.get("status") == "ok" and r.get("display")
            else html.escape(step_subject(call.name, call.arguments, r)))
    return f"<div class='g'><span class='c'>{html.escape(str(name))}</span><span class='v'>{work}</span></div>"


def thought_html(text: str) -> str:
    """Gemini's own summary of its thinking: short paragraphs, its **headings** in bold."""
    paras = [p.strip() for p in re.split(r"\n\s*\n", text or "") if p.strip()]
    out = []
    for para in paras:
        line = re.sub(r"\*\*(.+?)\*\*", lambda m: f"<b>{m.group(1)}</b>", html.escape(para))
        out.append("<p>" + line.replace("\n", "<br>") + "</p>")
    return "<div class='pl-think'>" + "".join(out) + "</div>"


def process_html(ans: Answer, steps: list) -> str:
    """How Gemini got the answer, in the order it happened: Gemini's thinking (its own summary), each tool it
    called with the calculation the tool's code ran (brief F4: the code computes every number), then Gemini
    writing the answer and the number check.

    steps: (tool call, calculation lines) pairs, in the order Gemini made the calls.
    """
    thoughts = list(getattr(ans, "thoughts", None) or [])
    rows = []

    def think(upto: int) -> None:                 # Gemini's thinking before tool call number `upto`
        while thoughts and thoughts[0].get("before_call", 0) <= upto:
            rows.append("<div class='s think'><span class='n'>✦</span><div class='b'><div class='h'>Gemini's "
                        f"thinking</div>{thought_html(thoughts.pop(0).get('text', ''))}</div></div>")

    number = 0
    for start, group in _groups(steps):
        think(start)
        number += 1
        call = group[0][0]
        label = SEARCH_LABEL if call.name == SEARCH else TOOL_NAMES.get(call.name, call.name)
        if len(group) == 1:
            lines = _without_subject(group[0][1], call.result)
            subject = step_subject(call.name, call.arguments, call.result)
            times = ""
            body = (calculation_html(lines) if lines else
                    f"<div class='r'>Result: <b>{html.escape(str(call.result.get('display')))}</b></div>"
                    if call.result.get("status") == "ok" and call.result.get("display") else "")
        else:                                     # the same tool for many categories: one step, one row each
            subject = f"once for each of {len(group)} categories"
            times = f" <span class='x'>× {len(group)}</span>"
            body = "<div class='pl-group'>" + "".join(_group_row(c, lines) for c, lines in group) + "</div>"
        rows.append(f"<div class='s'><span class='n'>{number}</span><div class='b'><div class='h'>Gemini called "
                    f"<span class='fn'>{html.escape(call.name)}</span>{times}</div><div class='w'>{html.escape(label)}"
                    + (f": {html.escape(subject)}" if subject else "") + f"</div>{body}</div></div>")
    think(len(steps) + 1)
    if ans.status != ERROR:
        if ans.status == DECLINED:
            kind, head, say = "", "Gemini declined", "The data does not hold this answer, so Gemini says so."
        elif ans.unsupported_numbers:
            kind, head = " warn", "Gemini wrote the answer"
            say = ("Number check: " + ", ".join(ans.unsupported_numbers) + " did not come from the steps above. "
                   "Check before quoting.")
        else:
            kind, head = " ok", "Gemini wrote the answer"
            say = "Number check passed: every figure in the answer comes from the steps above."
        mark = "✓" if kind == " ok" else "!" if kind == " warn" else str(len(steps) + 1)
        rows.append(f"<div class='s{kind}'><span class='n'>{mark}</span><div class='b'><div class='h'>{head}</div>"
                    f"<div class='w'>{html.escape(say)}</div></div></div>")
    return "<div class='pl-proc'>" + "".join(rows) + "</div>"


def _show_answer(ans: Answer, cpi=None, turn: int = 0) -> None:
    thoughts = getattr(ans, "thoughts", None) or []
    if ans.tool_calls or thoughts:
        # How Gemini got the answer comes first, between the question and the answer: its thinking in its own
        # words, each tool it called with the calculation the tool's code ran (the formula with the stored
        # values put in, built from the tool result, never by the model: brief F4, src/dashboard/workings.py;
        # feedback of 6 December 2026), then Gemini writing the answer and the number check. It opens by
        # itself when there is thinking or a calculation to show.
        steps = [(call, workings.calculation_lines(call.name, call.result, cpi)) for call in ans.tool_calls]
        n = len(_groups(steps)) + len(thoughts) + (ans.status != ERROR)
        with st.expander(f"How Gemini got this answer · {n} step{'s' if n != 1 else ''}",
                         expanded=ans.status != DECLINED and (bool(thoughts) or any(lines for _, lines in steps))):
            st.markdown(process_html(ans, steps), unsafe_allow_html=True)
            raw = st.toggle("Show the data each step returned", value=False,
                            key=f"qa_raw_{st.session_state.get(SESSION_KEY, '')}_{turn}")
            if raw:                               # the tools' own records, for checking every figure
                for i, (call, _) in enumerate(steps, 1):
                    st.caption(f"Tool call {i} · {call.name}")   # tool calls, not the numbered steps above
                    st.json({"tool": call.name, "arguments": call.arguments, "result": call.result},
                            expanded=False)
    if ans.status == ERROR:
        st.error(ans.answer)
    else:
        st.markdown(safe_markdown(ans.answer))
        if ans.status == DECLINED:
            st.caption("The app declined because the data does not hold this answer.")
        if ans.unsupported_numbers:
            st.warning("Check this answer: these numbers were not produced by the app's calculations: "
                       + ", ".join(ans.unsupported_numbers) + ". Do not quote them without checking.")
    show_sources(ans)                             # F5: citations and the passages behind them
    st.caption(model_line(ans))


def _key_box(app_key: str | None) -> str | None:
    """The "Gemini API key" box: a visitor's own key is used first, then the app's key, if it has one."""
    key, whose = active_key(st.session_state.get(USER_KEY), app_key)
    label = {"yours": "Gemini API key: yours, for this session",
             "app": "Gemini API key: the app's key (you can use your own)",
             "none": "Gemini API key: needed to ask questions"}[whose]
    with st.expander(label, expanded=whose == "none"):
        st.text_input("Your Gemini API key", type="password", key=USER_KEY, placeholder="Paste your key here",
                      help="Press Enter after pasting. Clear the box to stop using your key.")
        note = (f"Get a free key at [Google AI Studio]({KEY_PAGE}). Your key is used only for your questions in "
                "this browser session, under your own Google account's limits. It is not saved, not written to the "
                "query log, the database or the report, and it is forgotten when you close the tab.")
        if app_key:
            note += " Leave the box empty to use the app's key."
        st.caption(note)
    return key


def examples(documents: bool) -> list[str]:
    """The example questions; the document example only where the document search can run."""
    return EXAMPLES + ([DOCUMENT_EXAMPLE] if documents else [])


def render_ask(data) -> None:
    st.markdown("<p class='pl-section'>Ask a question about the data</p>"
                "<p class='pl-section-sub'>Ask in plain English about Bahrain's CPI. Every number in the "
                "answer is computed by the app from iGA's published data; the model only writes the words.</p>",
                unsafe_allow_html=True)
    documents = SV.documents_available()
    version = SV.render(documents)                       # F10: model name, settings, v1/v2
    key = _key_box(api_key())
    if not key:
        st.info("To ask questions, paste your free Gemini API key in the **Gemini API key** box above "
                f"([get one at Google AI Studio]({KEY_PAGE})). On your own computer you can instead put it in "
                f"`.streamlit/secrets.toml` as `{settings.API_KEY_NAME} = \"...\"`; the README explains each step. "
                "The rest of the dashboard works without a key.")
        return

    turns: list[Answer] = st.session_state.setdefault(TURNS_KEY, [])
    conversation = st.container()          # earlier turns, and a new question as soon as it is asked
    with conversation:
        for n, ans in enumerate(turns, 1):
            with st.chat_message("user"):
                st.markdown(safe_markdown(ans.question))
            with st.chat_message("assistant"):
                _show_answer(ans, data.cpi, turn=n)

    intro = st.empty()                     # examples and privacy note, removed as soon as a question is asked
    if not turns:
        with intro.container():
            st.caption("Examples: " + " · ".join(f"“{q}”" for q in examples(documents)))
            st.caption("Questions and answers are stored so the group can analyse how the tool is used, so "
                       "please don't type personal information.")
    with st.form("qa_form", clear_on_submit=True):
        question = st.text_input("Your question", max_chars=settings.MAX_QUESTION_CHARS,
                                 placeholder=FOLLOW_UP_PLACEHOLDER if turns else FIRST_PLACEHOLDER)
        asked = st.form_submit_button("Ask", type="primary")
    session = st.session_state.setdefault(SESSION_KEY, uuid.uuid4().hex[:12])
    if turns:
        left, right = st.columns([1, 1])
        if left.button("Start a new conversation"):
            st.session_state[TURNS_KEY] = []
            st.session_state.pop(SESSION_KEY, None)    # a new conversation gets a new id, so turns restart at 1
            st.rerun()
        right.download_button("Download this conversation's log (JSONL)",
                              query_log.conversation_jsonl(turns, session),
                              file_name=f"pricelens_questions_{session}.jsonl", mime="application/json",
                              key="dl_qa_log")
        st.caption("To keep these answers with the dashboard figures, use **Download the summary report** "
                   "in the sidebar.")
    if asked and question.strip():
        intro.empty()
        with conversation:                 # the question appears at once, with the answer being worked out below it
            with st.chat_message("user"):
                st.markdown(safe_markdown(question))
            with st.chat_message("assistant"):
                with st.spinner("Gemini is working out the answer"):      # the moving dots come from the page style
                    with SV.using(version):             # this visitor's v1/v2 choice, for this question only
                        ans = DataQA(data, make_client(key), documents=load_document_tools()).ask(
                            question, history=turns)
        turn = len(turns) + 1
        query_log.write(ans, session=session, turn=turn)                        # F10: JSONL, written first
        # Enhancement 1: the database. Saved in the background, so the answer is shown without waiting for it.
        query_store.save_later(query_log.record(ans, session=session, turn=turn))
        turns.append(ans)
        st.rerun()
