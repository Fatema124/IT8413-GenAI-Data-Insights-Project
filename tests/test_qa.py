"""Tests for questions over the data (F4). They need no API key and no network.

A fake Gemini client replays scripted model turns (built from the real
google-genai types), so the tests check everything the app does around the
model: the request it sends, running the tools, passing the results back,
the number check, refusals, follow-ups, limits and errors.
"""
from __future__ import annotations

import json

import pytest
from google.genai import types

from src.qa import numbers as N
from src.qa import settings
from src.qa.engine import (ANSWERED, CALCULATE, DECLINED, ERROR, TOOL_LIST, DataQA, calculate,
                           explain_error, for_model, gemini_declarations)
from src.qa.prompts import SYSTEM_PROMPT
from tests.fixtures import make_all


@pytest.fixture(scope="module")
def data(tmp_path_factory):
    from src.pipeline.run import build
    return build(make_all(tmp_path_factory.mktemp("raw_qa")))


# --------------------------------------------------------------------------
# A fake Gemini client
# --------------------------------------------------------------------------
def call(name, call_id=None, **args):
    return types.Part(function_call=types.FunctionCall(name=name, args=args, id=call_id))


def text(t):
    return types.Part(text=t)


def turn(*parts, prompt=100, output=20, thinking=None):
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role="model", parts=list(parts)), finish_reason="STOP")],
        usage_metadata=types.GenerateContentResponseUsageMetadata(
            prompt_token_count=prompt, candidates_token_count=output, thoughts_token_count=thinking,
            total_token_count=prompt + output + (thinking or 0)))


class FakeModels:
    def __init__(self, script):
        self.script = list(script)
        self.requests = []

    def generate_content(self, model, contents, config):
        self.requests.append({"model": model, "contents": list(contents), "config": config})
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


class FakeClient:
    def __init__(self, *script):
        self.models = FakeModels(script)


def function_responses(request):
    return [p.function_response for c in request["contents"] for p in (c.parts or []) if p.function_response]


# --------------------------------------------------------------------------
# The request sent to Gemini
# --------------------------------------------------------------------------
def test_request_uses_the_proposal_model_prompt_and_all_tools(data):
    client = FakeClient(turn(text("The headline CPI was 102.4 in March 2026.")))
    DataQA(data, client).ask("What was the headline CPI in March 2026?")
    req = client.models.requests[0]
    cfg = req["config"]
    assert req["model"] == settings.MODEL == "gemini-3.5-flash-lite"
    assert cfg.system_instruction == SYSTEM_PROMPT
    assert cfg.temperature == settings.TEMPERATURE == 0.0
    assert cfg.automatic_function_calling.disable is True          # the app runs the tools itself
    names = [d.name for d in cfg.tools[0].function_declarations]
    assert names == [d["name"] for d in TOOL_LIST] and CALCULATE in names and "get_change" in names
    assert req["contents"][-1].role == "user"
    assert req["contents"][-1].parts[0].text == "What was the headline CPI in March 2026?"


def test_prompt_states_the_rules_the_brief_asks_for():
    p = SYSTEM_PROMPT
    assert settings.NOT_AVAILABLE_SENTENCE in p                     # F7 refusal sentence
    assert "Every number in your answer must come from a tool result" in p    # F4
    for word in ["month-on-month", "year-on-year", "April 2019 = 100", "forecasts", "causes",
                 'measure "base"', "get_series", 'operation "difference"']:
        assert word in p
    assert "August 2026" in p


def test_tool_declarations_are_valid_for_the_gemini_sdk():
    decls = gemini_declarations()
    assert [d.name for d in decls] == [d["name"] for d in TOOL_LIST]
    by_name = {d.name: d for d in decls}
    assert by_name["data_coverage"].parameters is None          # the API rejects empty "properties"
    assert by_name["list_categories"].parameters.required is None
    assert by_name["get_change"].parameters.required == ["category", "month", "measure"]
    assert by_name["get_change"].parameters.properties["measure"].enum == ["index", "mom", "yoy", "base"]
    assert by_name["calculate"].parameters.properties["a"].type == types.Type.NUMBER
    for d in decls:
        assert d.description


# --------------------------------------------------------------------------
# Answering with tools
# --------------------------------------------------------------------------
def test_direct_lookup_runs_the_tool_and_passes_the_result_back(data):
    # Development question 26: headline CPI in March 2026 = 102.4
    client = FakeClient(
        turn(call("get_index", call_id="c1", category="headline", month="2026-03"), prompt=300, output=15),
        turn(text("The headline CPI in March 2026 was 102.4 (April 2019 = 100)."), prompt=500, output=25,
             thinking=10),
    )
    ans = DataQA(data, client).ask("What was the headline CPI in March 2026?")
    assert ans.status == ANSWERED and ans.verified and ans.unsupported_numbers == []
    assert [c.name for c in ans.tool_calls] == ["get_index"]
    assert ans.tool_calls[0].result["status"] == "ok" and ans.tool_calls[0].result["display"] == "102.4"
    assert ans.tokens == {"prompt": 800, "output": 40, "thinking": 10, "total": 850}
    assert ans.model_calls == 2 and ans.latency_s >= 0
    # the second request carries the model's call and the tool's answer, with the same id
    second = client.models.requests[1]
    fr = function_responses(second)
    assert len(fr) == 1 and fr[0].name == "get_index" and fr[0].id == "c1"
    assert fr[0].response["display"] == "102.4"
    assert any(p.function_call for c in second["contents"] for p in (c.parts or []))


def test_model_sees_index_values_to_one_decimal_but_the_record_keeps_them_whole(data):
    r = {"status": "ok", "value": 8.1653, "current_index": 133.0, "previous_index": 122.9565,
         "average_2019": 99.9026, "ranking": [{"previous_index": 76.0154, "value": 17.2134}], "period": "2026-08"}
    m = for_model(r)
    assert m["previous_index"] == 123.0 and m["average_2019"] == 99.9 and m["ranking"][0]["previous_index"] == 76.0
    assert m["value"] == 8.1653 and m["ranking"][0]["value"] == 17.2134 and m["period"] == "2026-08"
    client = FakeClient(turn(call("get_change", category="04.5", month="2026-08", measure="yoy")), turn(text("Done.")))
    ans = DataQA(data, client).ask("Electricity yoy August 2026?")
    sent = function_responses(client.models.requests[1])[0].response
    kept = ans.tool_calls[0].result
    assert sent["previous_index"] == round(kept["previous_index"], 1)
    assert kept["previous_index"] == pytest.approx(76.02, abs=0.005)      # planted fixture value, unrounded


def test_several_tool_calls_in_one_turn_are_all_answered(data):
    client = FakeClient(
        turn(call("get_index", category="04.5", month="2026-08"), call("get_change", category="04.5",
             month="2026-08", measure="mom")),
        turn(text("Electricity, Gas and Other Fuels was 89.1 in August 2026, up 6.3% on July.")),
    )
    ans = DataQA(data, client).ask("Electricity index and monthly change in August 2026?")
    assert [c.name for c in ans.tool_calls] == ["get_index", "get_change"]
    assert len(function_responses(client.models.requests[1])) == 2
    assert ans.verified, ans.unsupported_numbers


def thought(t):
    return types.Part(text=t, thought=True)


def test_geminis_thinking_is_kept_in_order_and_never_becomes_the_answer(data):
    # 16 December 2026: the app shows how Gemini got each answer, in Gemini's own words (thought summaries)
    client = FakeClient(
        turn(thought("**Finding the change**\n\nThe user wants food prices; I will ask get_change for 01."),
             call("get_change", category="01", month="2026-03", measure="yoy")),
        turn(thought("The tool returned the change; prices rose 99 points"), text("Food prices changed.")))
    ans = DataQA(data, client).ask("Food prices this March?")
    assert [t["before_call"] for t in ans.thoughts] == [0, 1]              # before the call, then after it
    assert "get_change" in ans.thoughts[0]["text"] and ans.answer == "Food prices changed."
    assert ans.unsupported_numbers == []                    # numbers in Gemini's thinking are not answer figures
    config = client.models.requests[0]["config"]
    assert config.thinking_config.include_thoughts is True and settings.SHOW_THOUGHTS
    assert settings.as_dict()["thought_summaries"] is True and ans.to_record()["thoughts"] == ans.thoughts


def test_a_number_no_tool_returned_is_flagged(data):
    client = FakeClient(
        turn(call("get_index", category="headline", month="2026-03")),
        turn(text("The headline CPI in March 2026 was 102.4, about 3.7% higher than a year before.")),
    )
    ans = DataQA(data, client).ask("What was the headline CPI in March 2026?")
    assert ans.status == ANSWERED
    assert ans.unsupported_numbers == ["3.7"] and not ans.verified


def test_an_answer_without_any_tool_call_cannot_quote_figures(data):
    client = FakeClient(turn(text("Headline CPI was 101.9 in March 2026.")))
    ans = DataQA(data, client).ask("What was the headline CPI in March 2026?")
    assert ans.tool_calls == [] and ans.unsupported_numbers == ["101.9"]     # 2026 and March come from the question


def test_bad_input_is_returned_to_the_model_to_fix(data):
    client = FakeClient(
        turn(call("get_index", category="headline", month="last month")),
        turn(call("get_index", category="headline", month="2026-08")),
        turn(text("I used August 2026, the latest month.")),
    )
    ans = DataQA(data, client).ask("What was the CPI last month?")
    assert [c.status for c in ans.tool_calls] == ["bad_input", "ok"]
    assert "relative" in ans.tool_calls[0].result["message"]


# --------------------------------------------------------------------------
# Refusal (F7)
# --------------------------------------------------------------------------
def test_not_available_result_leads_to_a_declined_answer(data):
    # Development question 20: headline CPI in December 2009 is not in any source
    client = FakeClient(
        turn(call("get_index", category="headline", month="2009-12")),
        turn(text(f"{settings.NOT_AVAILABLE_SENTENCE} The data starts in 2010.")),
    )
    ans = DataQA(data, client).ask("What was the headline CPI in December 2009?")
    assert ans.tool_calls[0].status == "not_available"
    assert ans.status == DECLINED and ans.verified


def test_partial_answer_is_answered_not_declined(data):
    client = FakeClient(turn(text(f"Housing fell. {settings.NOT_AVAILABLE_SENTENCE} (the weights)")))
    assert DataQA(data, client).ask("Weight and change?").status == ANSWERED


def test_refusal_without_a_tool_call_for_a_forecast(data):
    client = FakeClient(turn(text(f"{settings.NOT_AVAILABLE_SENTENCE} The data records past prices only.")))
    ans = DataQA(data, client).ask("What will the headline CPI be in December 2026?")
    assert ans.status == DECLINED and ans.tool_calls == []


# --------------------------------------------------------------------------
# The calculate tool
# --------------------------------------------------------------------------
def test_calculate_gap_between_households(data):
    # Development question 13(b): Bahraini 119.6 is 18.0 points above non-Bahraini 101.6
    client = FakeClient(
        turn(call("compare_households", category="Restaurants and Hotels", month="2026-08", measure="index")),
        turn(call("calculate", operation="difference", a=119.6, b=101.6)),
        turn(text("In August 2026 the Bahraini index was 119.6 and the non-Bahraini index 101.6, "
                  "a gap of 18.0 points; the national figure was 115.0.")),
    )
    ans = DataQA(data, client).ask("How did Restaurants and Hotels compare across households in August 2026?")
    calc = ans.tool_calls[1].result
    assert calc["status"] == "ok" and calc["display"] == "18.0" and calc["value"] == pytest.approx(18.0)
    assert ans.verified, ans.unsupported_numbers


def test_calculate_refuses_numbers_that_no_tool_returned(data):
    client = FakeClient(
        turn(call("calculate", operation="difference", a=119.6, b=101.6)),
        turn(text("I could not compute it.")),
    )
    ans = DataQA(data, client).ask("Gap?")
    assert ans.tool_calls[0].status == "bad_input"
    assert "did not come from a tool result" in ans.tool_calls[0].result["message"]


def test_numbers_the_model_sent_are_not_evidence(data):
    # a refused calculation echoes the model's own numbers; they must not make the answer "verified"
    client = FakeClient(
        turn(call("calculate", operation="difference", a=50.5, b=10.0)),
        turn(text("The gap is 50.5 minus 10, so 40.5 points.")),
    )
    ans = DataQA(data, client).ask("Gap?")
    assert ans.unsupported_numbers == ["50.5", "40.5"]


@pytest.mark.parametrize("op,a,b,display", [
    ("difference", 119.6, 101.6, "18.0"), ("percent_change", 122.96, 133.0, "+8.2%"),
    ("percent_change", 89.93, 88.9, "-1.1%"), ("ratio", 133.0, 122.96, "1.08"),
])
def test_calculate_operations(op, a, b, display):
    r = calculate(op, a, b, known={a, b})
    assert r["status"] == "ok" and r["display"] == display


def test_calculate_rejects_bad_requests():
    assert calculate("power", 1, 2, known={1.0, 2.0})["status"] == "bad_input"
    assert calculate("ratio", 5, 0, known={5.0, 0.0})["status"] == "bad_input"
    assert calculate("difference", "x", 2, known={2.0})["status"] == "bad_input"


def test_calculate_with_wrong_argument_names_does_not_crash(data):
    client = FakeClient(turn(call("calculate", operation="difference", x=1)), turn(text("Sorry.")))
    ans = DataQA(data, client).ask("Gap?")
    assert ans.tool_calls[0].status == "bad_input" and ans.status == ANSWERED


# --------------------------------------------------------------------------
# Follow-up questions (F8 groundwork)
# --------------------------------------------------------------------------
def test_follow_up_sends_the_earlier_turn_and_may_reuse_its_figures(data):
    qa = DataQA(data, FakeClient(
        turn(call("get_index", category="11", month="2026-08")),
        turn(text("The Restaurants and Hotels index was 115.0 in August 2026.")),
    ))
    first = qa.ask("What was the Restaurants and Hotels index in August 2026?")
    client = FakeClient(
        turn(call("compare_households", category="11", month="2026-08", measure="index")),
        turn(text("Bahraini households: 119.6; non-Bahraini: 101.6; national 115.0.")),
    )
    second = DataQA(data, client).ask("How did it compare for Bahraini and non-Bahraini households?",
                                      history=[first])
    contents = client.models.requests[0]["contents"]
    assert [c.role for c in contents] == ["user", "model", "user"]
    assert contents[0].parts[0].text == first.question and contents[1].parts[0].text == first.answer
    assert second.verified, second.unsupported_numbers


def test_history_is_limited_and_skips_failed_turns(data):
    qa = DataQA(data, FakeClient(*[turn(text(f"Answer {i}.")) for i in range(5)]))
    history = [qa.ask(f"Question {i}?") for i in range(5)]
    history[-1].status = ERROR
    client = FakeClient(turn(text("Fine.")))
    DataQA(data, client).ask("Next?", history=history)
    sent = [c.parts[0].text for c in client.models.requests[0]["contents"] if c.role == "user"]
    assert sent == ["Question 1?", "Question 2?", "Question 3?", "Next?"][-(settings.HISTORY_TURNS + 1):]


# --------------------------------------------------------------------------
# Limits and failures: ask() never raises
# --------------------------------------------------------------------------
def test_too_many_tool_rounds_stops_without_an_answer(data):
    loop = [turn(call("data_coverage")) for _ in range(settings.MAX_TOOL_ROUNDS + 1)]
    ans = DataQA(data, FakeClient(*loop)).ask("Loop forever?")
    assert ans.status == ERROR and "more steps" in ans.answer
    assert ans.model_calls == settings.MAX_TOOL_ROUNDS + 1 and len(ans.tool_calls) == settings.MAX_TOOL_ROUNDS


def test_api_error_becomes_a_friendly_message(data):
    class RateLimited(Exception):
        code = 429
    waits = []
    client = FakeClient(*[RateLimited("RESOURCE_EXHAUSTED")] * 3)
    ans = DataQA(data, client, sleep=waits.append).ask("Anything?")
    assert ans.status == ERROR and "limit" in ans.answer and "RESOURCE_EXHAUSTED" in ans.error
    assert waits == list(settings.RETRY_WAITS_S) and ans.retries == 2 and len(client.models.requests) == 3


def test_a_busy_model_is_retried_and_then_answers(data):
    class Busy(Exception):
        code = 503
    waits = []
    client = FakeClient(Busy("UNAVAILABLE"), turn(text("Hello.")))
    ans = DataQA(data, client, sleep=waits.append).ask("Hi?")
    assert ans.status == ANSWERED and ans.answer == "Hello." and ans.retries == 1 and waits == [3]


def test_other_errors_are_not_retried(data):
    class BadKey(Exception):
        code = 400
    client = FakeClient(BadKey("API key not valid"))
    ans = DataQA(data, client, sleep=lambda s: None).ask("Hi?")
    assert ans.status == ERROR and ans.retries == 0 and "key" in ans.answer


def test_tokens_used_before_a_failure_are_kept(data):
    class Down(Exception):
        code = 503
    client = FakeClient(turn(call("data_coverage"), prompt=100, output=5), *[Down("unavailable")] * 3)
    ans = DataQA(data, client, sleep=lambda s: None).ask("Anything?")
    assert ans.status == ERROR and ans.tokens["prompt"] == 100 and len(ans.tool_calls) == 1


def test_empty_model_reply_is_an_error(data):
    empty = types.GenerateContentResponse(candidates=[], prompt_feedback=None)
    ans = DataQA(data, FakeClient(empty)).ask("Anything?")
    assert ans.status == ERROR and ans.error.startswith("The model returned no answer")


def test_thought_parts_are_not_shown_as_the_answer(data):
    client = FakeClient(turn(types.Part(text="thinking about it", thought=True), text("Done.")))
    assert DataQA(data, client).ask("Hi?").answer == "Done."


@pytest.mark.parametrize("q,msg", [("", "type a question"), ("x" * (settings.MAX_QUESTION_CHARS + 1), "under")])
def test_empty_or_long_question_is_not_sent(data, q, msg):
    client = FakeClient()
    ans = DataQA(data, client).ask(q)
    assert ans.status == ERROR and msg in ans.answer and client.models.requests == []


@pytest.mark.parametrize("code,word", [(429, "limit"), (403, "key"), (404, "not found"), (503, "not responding"),
                                       (None, "technical problem")])
def test_error_messages(code, word):
    exc = Exception("boom")
    exc.code = code
    assert word in explain_error(exc)


def test_record_is_json_ready_for_the_query_log(data):
    client = FakeClient(turn(call("get_index", category="0", month="2026-03")), turn(text("It was 102.4.")))
    rec = DataQA(data, client).ask("Headline March 2026?").to_record()
    json.dumps(rec)
    for key in ["question", "answer", "status", "tool_calls", "tokens", "latency_s", "settings", "asked_at",
                "verified", "unsupported_numbers"]:
        assert key in rec
    assert rec["settings"]["model"] == settings.MODEL and rec["settings"]["version"] == settings.VERSION
    assert rec["settings"]["prompt"] == settings.PROMPT_VERSION and rec["retries"] == 0
    assert rec["tool_calls"][0]["name"] == "get_index"


# --------------------------------------------------------------------------
# The number check
# --------------------------------------------------------------------------
@pytest.mark.parametrize("answer,known,bad", [
    ("rose 8.2%", {8.1653}, []),                       # rounded to the decimals shown
    ("fell 1.1%", {-1.1432}, []),                      # sign written as a word
    ("was 123.0", {122.96}, []),
    ("was 123.1", {122.96}, ["123.1"]),
    ("about 8%", {8.1653}, []),
    ("about 9%", {8.1653}, ["9"]),                     # small numbers still checked when written as %
    ("over 12 months in 3 divisions", set(), []),      # small whole numbers used as words
    ("a gap of 3 points", set(), ["3"]),
    ("1,234.5 and 2026", {1234.5, 2026.0}, []),
    ("version v1 of 47.3", {47.3}, []),
])
def test_unsupported_numbers(answer, known, bad):
    assert N.unsupported_numbers(answer, known) == bad


def test_the_index_base_may_always_be_stated(data):
    client = FakeClient(turn(call("get_change", category="07", month="2026-07", measure="yoy")),
                        turn(text("Transport rose (April 2019 = 100; latest month August 2026).")))
    assert DataQA(data, client).ask("Transport yoy July 2026?").unsupported_numbers == []


def test_a_figure_the_user_wrote_is_not_evidence(data):
    client = FakeClient(turn(text("Yes, inflation was 5% in August 2026.")))
    ans = DataQA(data, client).ask("Was inflation 5% in August 2026?")
    assert ans.unsupported_numbers == ["5"]
    assert N.question_numbers("Code 04.5 in 2026-08, up 5%?") == {4.5, 2026.0, 8.0}


def test_numbers_in_tool_results_include_numbers_inside_text():
    found = N.numbers_in_result({"value": -1.1, "period": "2026-08", "unit": "index points (April 2019 = 100)",
                                 "ok": True, "missing": None, "list": [{"v": 89.93}]})
    assert {1.1, 2026.0, 8.0, 2019.0, 100.0, 89.93} <= found
    assert 1.0 not in found                            # True is not the number 1


def test_numbers_glued_to_a_word_in_a_passage_count_as_evidence():
    # iGA CPI Sep 2023 p. 8 reads "account for2.8%" in its text layer (passage D9-P8-w1)
    found = N.numbers_in_result({"passages": [{"id": "D9-P8-w1", "text": "Those items account for2.8% of "
                                               "the total weight. Beginning in April2019, rents..."}]})
    assert {2.8, 2019.0} <= found
    assert N.unsupported_numbers("They are 2.8% of the basket.", found) == []
    assert not {9.0, 8.0} & found                      # one letter before a digit (ids) adds nothing


def test_a_year_named_in_a_result_key_counts_as_evidence():
    # compare_annual_averages names the two years only in its keys; "compared to 2023" was flagged (05/12/2026)
    result = {"code": "11", "average_2023": 103.8833, "average_2024": 111.45, "change_pct": 7.2838,
              "arguments": {"year_a": 2022}}
    found = N.numbers_in_result(result)
    assert {2023.0, 2024.0} <= found and 2022.0 not in found          # the model's own arguments still prove nothing
    answer = "Prices rose by 7.3% in 2024 compared to 2023, from 103.9 to 111.5."
    assert N.unsupported_numbers(answer, found) == []


def test_a_number_glued_to_a_word_in_the_answer_is_still_not_a_figure():
    assert N.numbers_in_text("version v1 and for2.8") == []


# --------------------------------------------------------------------------
# The Streamlit section's helpers
# --------------------------------------------------------------------------
def test_api_key_from_environment(monkeypatch):
    from src.dashboard import ask
    monkeypatch.setattr(ask.st, "secrets", {})      # ignore a local .streamlit/secrets.toml
    monkeypatch.setenv(settings.API_KEY_NAME, "  test-key  ")
    assert ask.api_key() == "test-key"
    monkeypatch.setenv(settings.API_KEY_NAME, "")
    assert ask.api_key() is None


def test_a_visitors_own_key_comes_before_the_apps_key():
    from src.dashboard import ask
    assert ask.active_key("  AIza-visitor\n", "AIza-app") == ("AIza-visitor", "yours")   # pasted with spaces
    assert ask.active_key("", "AIza-app") == ("AIza-app", "app")
    assert ask.active_key("   ", None) == (None, "none")
    assert ask.active_key(None, None) == (None, "none")


def test_a_visitors_key_is_hidden_and_never_saved():
    from pathlib import Path

    from src.dashboard import ask
    folder = Path(ask.__file__).parent
    src = (folder / "ask.py").read_text(encoding="utf-8")
    assert 'type="password", key=USER_KEY' in src                    # shown as dots, kept in the session only
    assert "make_client(key)" in src                                 # the key is only handed to the client
    for name in ("query_log.py", "query_store.py", "report.py", "usage.py", "settings_view.py"):
        text = (folder / name).read_text(encoding="utf-8")
        assert ask.USER_KEY not in text and "USER_KEY" not in text and "api_key" not in text, name


def test_section_helpers(data):
    from src.dashboard import ask
    assert ask.safe_markdown("costs $5") == r"costs \$5"
    client = FakeClient(turn(call("get_index", category="0", month="2026-03")), turn(text("It was 102.4.")))
    ans = DataQA(data, client).ask("Headline March 2026?")
    line = ask.call_summary(ans.tool_calls[0].name, ans.tool_calls[0].result)
    assert line.startswith("Read an index value") and "**102.4**" in line
    assert ask.call_summary("get_index", {"status": "not_available", "message": "No data."}) == \
        "Read an index value: not available. No data."
    assert "Gemini 3.5 Flash-Lite" in ask.model_line(ans) and "tool call" in ask.model_line(ans)
    assert set(ask.TOOL_NAMES) == {d["name"] for d in TOOL_LIST}


def test_examples_are_not_test_set_questions():
    import csv
    import re
    from pathlib import Path

    from src.dashboard import ask
    banned = ["March 2026", "December 2009", "Restaurants and Hotels", "Meat", "December 2025", "January 2026"]
    shown = ask.examples(True) + [ask.FIRST_PLACEHOLDER, ask.FOLLOW_UP_PLACEHOLDER]
    assert not any(b in q for q in shown for b in banned)
    words = lambda s: set(re.findall(r"[a-z0-9]+", s.lower())) - {"the", "a", "of", "in", "for", "or", "and", "than",
                                                                   "what", "how", "did", "are", "is", "my", "as"}
    path = Path(__file__).resolve().parents[1] / "results" / "test_set.csv"
    for row in csv.DictReader(path.open(encoding="utf-8-sig")):
        test_words = words(row["question text"])
        for q in shown:                                          # no example is a reworded test question
            overlap = len(words(q) & test_words) / len(words(q) | test_words)
            assert overlap < 0.3, (q, row["question"])


def test_examples_use_everyday_words():
    # feedback of 6 December 2026: questions an employee would ask, not analyst wording
    from src.dashboard import ask
    jargon = ["cpi", "index", "year on year", "year-on-year", "division", "coicop", "headline", "non-bahraini"]
    for q in ask.examples(True) + [ask.FIRST_PLACEHOLDER, ask.FOLLOW_UP_PLACEHOLDER]:
        assert not any(j in q.lower() for j in jargon), q
    assert ask.DOCUMENT_EXAMPLE not in ask.examples(False)      # the live app has no documents
    assert ask.DOCUMENT_EXAMPLE in ask.examples(True)


def test_a_question_appears_at_once_and_the_examples_go():
    from pathlib import Path

    from src.dashboard import ask
    src = Path(ask.__file__).read_text(encoding="utf-8")
    block = src[src.index("if asked and question.strip():"):]
    # the examples are removed and the question is shown before the model is called
    assert block.index("intro.empty()") < block.index("st.markdown(safe_markdown(question))") < block.index(").ask(")
    assert "with conversation:" in block                          # above the question box, with earlier turns
    assert ask.FIRST_PLACEHOLDER != ask.FOLLOW_UP_PLACEHOLDER      # the box's hint changes after the first answer


# --------------------------------------------------------------------------
# v3 draft (possible second intervention, not run): the prompt only; v1 and v2 keep the v1 prompt
# --------------------------------------------------------------------------
# SHA-256 of the prompts that v1 and v2 were measured with. Their inputs (src/qa/prompts.py,
# src/documents/prompt.py, config.DATA_END, NOT_AVAILABLE_SENTENCE) last changed on 26-27/11/2026,
# before the runs of 28/11 and 30/11, and the values are those of commit 02f2983. If one fails, the
# v1 and v2 results no longer describe the tool: put the prompt back, do not update the hash.
V1_PROMPT_SHA256 = "fe94f84c9488a8aa9d107262bf81db4fe14db0c03758eacbcd2297fab897af52"
V1_PROMPT_WITH_DOCUMENTS_SHA256 = "3164426c85a5546a5e4771b5272388d3b40ea47f486caff02f445e11a58c4a55"


def test_the_v1_prompt_is_the_one_v1_and_v2_were_measured_with():
    import hashlib
    from src.documents.prompt import DOCUMENT_RULES
    assert hashlib.sha256(SYSTEM_PROMPT.encode("utf-8")).hexdigest() == V1_PROMPT_SHA256
    assert hashlib.sha256((SYSTEM_PROMPT + DOCUMENT_RULES).encode("utf-8")).hexdigest() == \
        V1_PROMPT_WITH_DOCUMENTS_SHA256


@pytest.fixture
def version():
    """Set the settings version for one test; v1 is put back afterwards."""
    def use(v):
        settings.VERSION = v
    yield use
    settings.VERSION = "v1"


def test_v1_and_v2_keep_the_v1_prompt_word_for_word(data, version):
    from src.qa.prompts import system_prompt
    assert system_prompt("v1") is SYSTEM_PROMPT and settings.PROMPT_VERSIONS == {"v1": "v1", "v2": "v1", "v3": "v3", "v4": "v3"}
    for v in ("v1", "v2"):
        version(v)
        client = FakeClient(turn(text("It was 102.4.")))
        ans = DataQA(data, client).ask("What was the headline CPI in March 2026?")
        assert client.models.requests[0]["config"].system_instruction == SYSTEM_PROMPT
        assert (ans.settings["version"], ans.settings["prompt"]) == (v, "v1")


@pytest.fixture
def v3_change():
    """Choose one of the v3 candidate changes for one test; afterwards none is chosen, as in the draft."""
    from src.qa import prompts
    def use(aspect):
        prompts.V3_ASPECT = aspect
    yield use
    prompts.V3_ASPECT = None


def test_v3_has_no_prompt_until_one_change_is_chosen():
    from src.qa import prompts
    assert prompts.V3_ASPECT is None and set(prompts.V3_ASPECTS) == {"everyday-words", "refusal-scope"}
    with pytest.raises(ValueError, match="V3_ASPECT"):
        prompts.system_prompt("v3")


def test_v3_sends_the_chosen_change_and_records_it(data, version, v3_change):
    from src.qa.prompts import v3_prompt
    version("v3")
    for aspect in ("everyday-words", "refusal-scope"):
        v3_change(aspect)
        client = FakeClient(turn(text("It was 102.4.")))
        ans = DataQA(data, client).ask("What was the headline CPI in March 2026?")
        assert client.models.requests[0]["config"].system_instruction == v3_prompt(aspect) != SYSTEM_PROMPT
        assert (ans.settings["version"], ans.settings["prompt"]) == ("v3", f"v3-{aspect}")
        assert {k: v for k, v in ans.settings.items() if k not in ("version", "prompt")} == \
            {k: v for k, v in settings.as_dict().items() if k not in ("version", "prompt")}   # nothing else differs


def _rule_blocks(prompt):
    """[text before rule 1, rule 1, ..., rule 13], each rule up to the start of the next."""
    starts = [prompt.index(f"\n{n}. ") for n in range(1, 14)]
    assert starts == sorted(starts)                                  # the rules keep their numbers 1-13
    cuts = [0] + starts + [len(prompt)]
    return [prompt[a:b] for a, b in zip(cuts, cuts[1:])]


def test_each_v3_candidate_adds_to_one_rule_only():
    """Brief 7.5: one aspect per intervention. Each candidate keeps the v1 text and adds to one rule."""
    from src.qa.prompts import V3_ASPECTS, v3_prompt
    one, flat_v1 = _rule_blocks(SYSTEM_PROMPT), " ".join(SYSTEM_PROMPT.split())
    added = {"everyday-words": (10, ["People often use everyday words instead of the official category names",
                                     "Such a word does not make a question unclear",
                                     "name the official category in your answer",
                                     "A category's index never stands in for something the data does not record"]),
             "refusal-scope": (9, ["Broad questions and everyday wording do not change what the data contains",
                                   "gets that sentence as above (first only when no part can be answered)",
                                   "A cause or rule that a document passage states is answered from that passage"])}
    assert set(added) == set(V3_ASPECTS)
    for aspect, (rule, phrases) in added.items():
        text = v3_prompt(aspect)
        blocks = _rule_blocks(text)
        assert [n for n in range(14) if one[n] != blocks[n]] == [rule], aspect       # every other block is the same
        assert blocks[rule].startswith(one[rule]), aspect                          # text added, nothing removed
        flat = " ".join(blocks[rule].split())
        for words in phrases:
            assert words in flat and words not in flat_v1, (aspect, words)
        # the refusal sentence is unchanged and used as often as in v1 (F7); the F4 rule is kept
        assert text.count(settings.NOT_AVAILABLE_SENTENCE) == SYSTEM_PROMPT.count(settings.NOT_AVAILABLE_SENTENCE) >= 1
        assert "Every number in your answer must come from a tool result" in text


def test_the_v3_examples_avoid_the_check_and_the_held_out_questions():
    """The everyday-wording check would overstate a change written with its own words (and held-out
    questions must not guide a change, brief 7.1)."""
    import csv
    import re
    from src.pipeline import config
    from src.qa.prompts import V3_ASPECTS
    examples = re.findall(r'"([^"]+)"', V3_ASPECTS["everyday-words"][1])
    assert examples == ["healthcare", "cigarettes", "mobile phones", "furniture"]
    results = config.REPO_ROOT / "results"
    with open(results / "phrasing_check.csv", encoding="utf-8-sig", newline="") as fh:
        texts = [r["question text"].lower() for r in csv.DictReader(fh)]
    with open(results / "test_set.csv", encoding="utf-8-sig", newline="") as fh:
        texts += [r["question text"].lower() for r in csv.DictReader(fh) if r["split"] == "Held-out"]
    assert len(texts) == 25 and not [(e, t) for e in examples for t in texts if e in t]


def test_v3_cannot_be_built_from_a_changed_v1_prompt(version):
    from src.qa.prompts import _replace_once, system_prompt
    with pytest.raises(ValueError):
        _replace_once("a prompt without the v1 rule", "If the question itself is unclear", "x")
    with pytest.raises(KeyError):                  # an unknown prompt version has no prompt
        system_prompt("v9")
    version("v9")
    with pytest.raises(KeyError):                  # an unknown settings version has no prompt: fail, never guess
        settings.prompt_version()
