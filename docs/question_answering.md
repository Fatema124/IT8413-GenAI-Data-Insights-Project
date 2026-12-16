# Questions over the data (F4): design decisions

Lead: Eman Khamdan (proposal Section 4). This page records how F4 is built and why, for the report's
design section (brief Section 3: prompting, retrieval, tool use) and for reproducing every result.

## How one question is answered

1. The question is sent to **Gemini 3.5 Flash-Lite** with the system prompt
   ([`src/qa/prompts.py`](../src/qa/prompts.py)) and the declarations of 13 tools.
2. Gemini does not see the data. To give a figure it must call a tool, for example
   `get_change(category="food", month="2026-08", measure="yoy")`.
3. The app runs the tool ([`src/pipeline/tools.py`](../src/pipeline/tools.py)) over the prepared data and sends
   the JSON result back: the figure, the two stored index values it used and the dataset it came from.
4. Gemini may call more tools (at most 6 rounds), then writes the answer.
5. The app checks every number in the answer against the tool results
   ([`src/qa/numbers.py`](../src/qa/numbers.py)) and shows a warning beside any number that no tool returned.
6. The answer is shown after *How Gemini got this answer*, in the order it happened: Gemini's thinking in its
   own words (when Gemini thinks before answering, it returns a summary: `include_thoughts`), each tool Gemini
   called with the calculation the tool's code ran (the formula with the stored values), then Gemini writing the
   answer and the result of the number check; below the answer, the model, the time taken and the tokens used.
   When Gemini calls one tool for three or more categories in a row, those calls are one step with a row for each
   category (each yearly average shortened to its result; the monthly values stay in *Show the data each step
   returned*). The thinking is
   shown from 16 December 2026, after the evaluation runs: it changes what is shown, not the prompt, the tools,
   the model or the temperature, and it is never part of the answer text, so the number check does not see it.

Code: [`src/qa/engine.py`](../src/qa/engine.py) (the loop), [`src/dashboard/ask.py`](../src/dashboard/ask.py)
(the *Ask a question* tab). Tests: [`tests/test_qa.py`](../tests/test_qa.py).

## Decisions and reasons

| Decision | Reason |
|---|---|
| **Tool use for every number**, not the data placed in the prompt | Brief F4: "Any numeric figure that is given in an answer must be produced by code running over the data." Dataset 1 alone measured about 302,000 tokens in the baseline runs (a prompt with Dataset 1 and the documents used 323,544 input tokens, against about 21,200 for the documents with the answering rules and the question; the proposal had estimated 134,800; the largest single baseline prompt, Q09 with both datasets and the documents, used 407,656), and a model reading a long table can copy the wrong row. Placing the sources in the prompt is the *baseline* run, so v1 must differ from it. |
| **The model never sees the data** | It has no figures of its own to quote, so a figure in an answer either came from a tool or is visibly unsupported. |
| **The app runs the tools itself** (automatic function calling off) | Every call, its arguments and its result are recorded, shown to the user and kept for the query log (F10). |
| **A `calculate` tool** for differences, ratios and % changes between figures already returned | Some questions need a gap, e.g. development question 13: the Bahraini index is 18.0 points above the non-Bahraini one. Without this tool the model would subtract in its head. `calculate` refuses any number that no earlier tool result returned. For changes over time the prompt points to `get_change`, which uses the unrounded stored values. |
| **Number check after the answer** | The prompt asks for tool figures only; the check proves it. A number counts as supported if a tool result (or the question, or an earlier turn) holds a value that rounds to it at the decimals shown. Signs are ignored ("fell 1.1%"). Whole numbers up to 12 used as words ("12 months") are skipped unless written as % or points. Numbers the model itself sent (tool arguments, and messages that repeat them) do not count as evidence. Flagged numbers are shown, not hidden, and are recorded for the failure analysis ("the calculation was wrong", brief 7.4). |
| **One fixed refusal sentence**: "This is not available in the sources." | The app detects a refusal by this sentence, so refusal behaviour can be counted in the evaluation (brief 7.3). The prompt lists what the data never holds: forecasts, causes, prices at shops or of single products, governorates, anything before 2010. The brief (Brief A) warns that the series "carries no information about where [prices] are going next". |
| **The measure is always named** | The brief warns that month-on-month, year-on-year and since-base readings differ for the same category and month. With no measure in the question, the model uses year-on-year for "inflation" and says so; with no month it uses August 2026 and says so. |
| **Warnings are passed on** | Tool results carry `caution` (the 179 Dataset 2 values from 2022 that differ from iGA's Table 3) and `derived_note` (2010 values derived from 12-month changes). The prompt requires the answer to repeat them. |
| **Temperature 0** | The same question should give the same answer, so results can be reproduced. |
| **Last 3 questions and answers sent as context** | Follow-up questions (F8), such as "and for Bahraini households?". Figures from those turns also count as supported. Failed turns are not sent. |
| **Errors never become answers** | A rate limit, a wrong key or an empty reply is shown as a short message; the full error is kept in the record. |
| **Busy model retried** | Gemini sometimes answers "503: high demand". The app retries after 3 s and 10 s (also for a per-minute 429) and counts the retries in the record. Other errors are not retried. |
| **Partial answers** | If one part of a question cannot be answered, the app answers the other parts and uses the refusal sentence for the missing part. Only an answer that *opens* with the sentence counts as declined. |

## Settings (shown in the app; v2 changes exactly one)

From [`src/qa/settings.py`](../src/qa/settings.py), stored with every answer:

| Setting | v1 value |
|---|---|
| Model | `gemini-3.5-flash-lite` |
| Temperature | 0.0 |
| Max output tokens | 1024 |
| Max tool rounds | 6 |
| History turns | 3 |
| Retries when busy | 2 (after 3 s and 10 s) |
| Prompt | v1 (`src/qa/prompts.py`); the v3 draft makes one of three candidate changes, two of them to the prompt (see "Everyday wording" below) |

Candidates considered for the intervention (brief 7.5), before the failure analysis: a repair step that asks the
model to rewrite an answer whose numbers fail the check (this also fits the "self-verification" enhancement in
brief Section 10), more specific tool descriptions, or a change to the system prompt's rules. The failure
analysis found that most failures came from document search, not from these settings, so the intervention (v2)
was made there: the document search also uses the user's own question
([`failure_analysis.md`](failure_analysis.md)). The settings above are the same in v1 and v2; the v3 draft changes the
prompt or two data tools, and the v4 draft the temperature (see "Everyday wording" below).

## How the prompt was refined on the development set

Before v1 was fixed, the 12 development questions that use the data were run on Gemini (26/11/2026). The held-out
questions were not run. What the first run showed, and the prompt rule added for it:

| What happened | Rule added |
|---|---|
| Q28: "137.5, so 37.5% higher than April 2019". The model did the sum itself; the number check flagged it. | Never turn an index level into a %; use `get_change` with measure "base". |
| Q12: "the data does not record a change" between September 2025 and August 2026. | For other spans, use `get_series` and report the first and last values. |
| Q13(b): household values given, but not the gap or the order. | When comparing, give every value, the highest and lowest, and the gap with `calculate`. |
| Q21: correct "fell 2.9%" but without the two averages. | When giving a change, also give the two values it compares. |
| Q8: a stored value shown unrounded (76.0154). | Index values and averages to one decimal place; the app also rounds stored index values and averages to 1 d.p. in what the model sees (`for_model`), while the record keeps the full values. |
| Q16: "68" quoted from the prompt's own description of the data. | Numbers removed from the prompt's data description; coverage comes from `data_coverage`. |
| Q20: Gemini returned "503 high demand". | Retry (see above). |
| "April 2019 = 100" flagged when a tool result did not repeat it. | The base period and the latest month are always allowed in the number check. |

Final run (26/11/2026, after these changes): the 10 development data questions that this run could answer were
all correct, with no unsupported numbers and no retries (Q8, 12, 13a, 13b, 21, 23, 28 answered; Q16, 19, 20
declined). Q10 and Q30 need Dataset 3's weights, which were not loaded in that run; both declined the weight. Open point for the
failure analysis: when expenditure weights were not loaded (Q10, run without Dataset 3), the model declined the
weight but then offered a different figure (the highest index level) in its place, despite the rule against it.

## Everyday wording and broader questions (feedback of 06/12/2026; v3 and v4 drafts, not run)

The feedback of 06/12/2026 asked for answers that generalise better to broader questions and different wordings.
Brief 7.5 makes a further intervention aim at the failure category with the greatest number of failures, one
aspect at a time, and brief 7.1 keeps the held-out questions from guiding any change. So the order is:

1. **Re-run the 8 reworded development questions** ([`evaluation_plan.md`](evaluation_plan.md), Section 9.2, steps
   1 – 6), so that v2's failures are counted on the current wording. *Done on 11/12/2026: the 32 answers and
   NotebookLM's 8 are scored in the workbook.*
2. **Measure v2 on the everyday-wording check.** *Done on 11/12/2026 (sheet* Wording check*): 10 of 10 correct and
   complete, both unanswerable ones declined, 9 of 10 grounded (P10 cites no source, as Q10: get_contributions
   returns none).*
   [`results/phrasing_check.csv`](../results/phrasing_check.csv) holds 10 development questions (P08 – P30, each
   based on the development question with the same number) asked in everyday words, with that question's ground
   truth, type and source location. Each wording is meant to have one reading, the one the ground truth answers:
   "clothes and shoes" for Clothing and Footwear (code 03), not "clothes", whose closest category is Clothing
   (03.1, with other figures); "eating out and hotel stays" for Restaurants and Hotels (11), not "eating out"
   (Catering Services, 11.1). The frozen v2 answers it once:
   `python -m scripts.run_evaluation v2 --testset results/phrasing_check.csv --name v2-phrasing`. The answers are
   scored, and each failure categorised as in brief 7.4, by hand in a sheet of their own (Run label
   `v2-phrasing`, 10 rows); `scripts.scores_from_workbook` and `scripts.failure_analysis` are for the test set.
   **What the check covers:** other wordings of development questions, that is everyday words for categories and
   measures (8 items) and two unanswerable everyday questions (P16, P19). It does not test broad questions with
   more than one reading, or dates relative to today such as "last year" (P19's "these days" is in a question the
   data cannot answer anyway): 10 of the 15 held-out questions name 2025 or 2026, the years such words point to,
   so items of that kind would come close to held-out content. The broader-questions half of the feedback is
   therefore not measured, and the report should say so.
3. **Decide.** Count v2's failures per brief 7.4 category on the development material only: the 16 development
   questions (with the answers re-run at step 1) and the 10 check answers. Held-out failures are not counted, so
   no held-out question guides v3 (brief 7.1), in the same way as v1's development failures chose v2. The check's
   failures go into brief 7.4's categories like any other:
   - an everyday word matched to no category or the wrong one, including an answerable question declined because
     of it: "Other: everyday word not matched to its category";
   - an answered unanswerable question (P16, P19): "The sources do not contain the answer";
   - anything else: its own category, as on the test set.

   v3 aims at the category with the most failures:

   | Largest category | v3 |
   |---|---|
   | Other: everyday word not matched to its category | the draft's change `everyday-words` (rule 10) |
   | The sources do not contain the answer | the draft's change `refusal-scope` (rule 9) |
   | Retrieval returned the wrong passage | English titles for the Arabic articles ([`failure_analysis.md`](failure_analysis.md)) |
   | Other: the tool result carries no source | the draft's change `tool-sources` |
   | Right passage, and the model did not use it, or any other | a change for that category, still to be designed |

   If two categories tie, the group chooses one and records why (brief 7.5 asks for the category and the
   reasoning). Either way the check is reported as the evidence on the feedback, and v3's expected effect is
   written down before v3 is run.

   **The count on 11/12/2026** (workbook, *Results* and *Wording check*): v2's development failures are 2 "wrong
   passage" (Q04: MO 14/2008 Art. 1, Arabic; Q25: Know Your Right p. 7, English), 1 "right passage, and the model
   did not use it" (Q12) and 1 "Other: the tool result carries no source" (Q10); the check adds P10 to the last.
   No check answer failed on an everyday word or answered an unanswerable question. So "wrong passage" and "the
   tool result carries no source" are **tied at 2**: the group chooses between English titles (which would reach
   Q04 only, as Q25's page is in English) and `tool-sources`, and records why.

**Checked in the code on 06/12 and 10/12/2026, before any run:**

- The category matcher (`Toolbox.resolve_category` in [`src/pipeline/tools.py`](../src/pipeline/tools.py)) accepts
  official names, codes and parts of names only. Tested on the prepared data: "food", "transport", "education",
  "restaurants" and "communication" resolve; "rent" and "phone" match several categories; "rents", "housing
  rent", "petrol", "groceries", "eating out", "healthcare", "school fees", "clothes", "cars" and "mobile phones"
  match none; "fuel" and "electricity" resolve to the whole division 04. v1 rule 10 and the tool's own error
  ("Call list_categories to see every name and code") already point the model to `list_categories`; each extra
  call is a tool round, and the limit is 6.
- `resolve_month` accepts "now", "current" and "latest" (the latest month, 2026-08) and refuses "this month",
  "last month", "this year" and "last year" as relative, and "recently" and "past year" as unreadable; the v1
  prompt only says what to do when a question gives no month.
- v1 rule 10 tells the model to ask the user back when a question is unclear. The draft's `everyday-words`
  change says that an everyday word for a category does not make a question unclear.

**The v3 draft (not run): three candidate changes, one aspect each.** Brief 7.5 allows one aspect per
intervention, so [`src/qa/prompts.py`](../src/qa/prompts.py) holds three candidates, and v3 = v2's settings plus
the one that step 3 chooses (`V3_ASPECT`). Until `V3_ASPECT` is set there is no v3, and
`scripts/run_evaluation.py` refuses to run it. Two candidates change the prompt (`V3_ASPECTS`): each keeps the
whole v1 text and adds sentences to one rule (`tests/test_qa.py` checks this). The third, `tool-sources`
(`V3_OTHER_ASPECTS`, added 13/12/2026), keeps the v1 prompt and changes two data tools: compare_households and
get_contributions return the datasets they used in a `sources` field, as every other data tool does
(`src/pipeline/tools.py`, `Toolbox(sources_everywhere=True)`; nothing else in their results changes, and v1 and
v2 call them as measured, which `tests/test_run_evaluation.py` checks). An answer records the change it used
(`v3-everyday-words`, `v3-refusal-scope` or `v3-tool-sources`):

| Change | Rule | Adds | Prompt (characters; with the document rules) |
|---|---|---|---|
| `everyday-words`: the wording of the prompt | 10 | People often use everyday words for categories (the examples, "healthcare", "cigarettes", "mobile phones" and "furniture", are words of neither the check nor a held-out question). Such a word does not make a question unclear: the model maps it to the closest category, calling `list_categories` when the tool finds no match or several, and names the official category in the answer. A category's index never stands in for something the data does not record, such as the price of a single product. | 4,553 → 5,062 (7,079 → 7,588) |
| `refusal-scope`: the instructions used for refusals | 9 | Broad questions and everyday wording do not change what the data contains: a question, or the part of one, that needs a forecast, the cause of a price change, the price of a single product or at a named shop, or a figure by governorate gets the refusal sentence as v1 rule 9 says (first only when no part can be answered). A cause or rule that a document passage states is answered from that passage (for example a shop's obligations, Q04, or what iGA's release says about a change, Q12). | 4,553 → 4,964 (7,079 → 7,490) |

Three further ideas of 06/12 are not in the draft: relative dates such as "last year" (rule 3), answering a broad
question's most likely reading instead of asking back (rule 10), and a sentence of context after each figure
(rule 12). The check has no items for them, so step 3 could never choose them; they would need items first, away
from held-out content.

**What does not change.** Model, temperature, the output limit (1,024 tokens), tool rounds (6), history,
retrieval (v2's settings), the document rules (`docs-v1`), the refusal sentence and the number check; the tools
too, except the two that `tool-sources` changes, and the prompt, except with a prompt change. v1 and v2
send exactly the prompt they were measured with: `tests/test_qa.py` pins its SHA-256 with and without the
document rules, and `tests/test_documents_qa.py` checks what v1 and v2 send. The app's settings panel offers v1
and v2 only; v3 would be added to it once evaluated.

**The v4 draft (not run): v3 at temperature 1.0.** The tutor's feedback of 06/12/2026 asked for temperature 1,
which is also Google's default for Gemini 3 models (v1 – v3 use 0, so the same question gets the same answer). v4
is v3 with that one change (`src/qa/settings.py`, `TEMPERATURES`), so it is measured against v3 and only after it:
`scripts/run_evaluation.py` refuses `v4` until v3's development questions have answers. It is run and frozen the
same way as v3 (`python -m scripts.run_evaluation v4 --split development`, then `--split held-out` once), and
scored in the *v4* rows of the workbook. With temperature 1 the same question can get different answers, so a
repeat of a few development questions shows how much the answers vary.

**Expected effect, to be completed at step 3, before any v3 run.**
- `tool-sources`: the answers that use compare_households or get_contributions get a citation (Q10 and P10 on the
  development material become grounded); accuracy, refusals and completeness are not expected to change, and the
  prompt does not grow (each of the two tool results gains one short field).
- The document rules are added after the prompt's 13 rules, so `refusal-scope` can change document answers too, for example a
  document question declined although its passage was given (Q02). `everyday-words` concerns data questions, and
  every v2 failure on the development questions is a passage failure (Q02, Q12, Q25), so no gain is expected from
  it on the test set; its evidence is the check.
- Cost and response time: the prompt grows by 509 characters (`everyday-words`) or 411 (`refusal-scope`) on every
  model call, and an extra `list_categories` call can add a tool round (the limit is 6).
- Possible losses: `everyday-words` could map a word to a category the question did not mean (the answer names
  the category, so a reader can see it); `refusal-scope` could make the model decline a part it could answer; the
  unanswerable questions (Q15 – Q20) must still be declined.

**How v3 is measured, if step 3 chooses a change of the draft.**
1. Set `V3_ASPECT` in `src/qa/prompts.py` to that change, and write its expected effect here.
2. `python -m scripts.run_evaluation v3 --split development`; score the 16 answers and compare them with v2's on
   the same wording (step 1). v3 may be changed at this point only, on development questions only; after any
   change, run this step again.
3. Freeze v3: write the SHA-256 of `system_prompt("v3")`, with and without the document rules, into
   `tests/test_qa.py` as for v1. Then `python -m scripts.run_evaluation v3 --split held-out` (the 15 held-out
   questions, once: the script refuses them while a development question has no v3 answer, or only a run error,
   and refuses a second run unless `--rerun-held-out` is given).
4. After the freeze, `python -m scripts.run_evaluation v3 --testset results/phrasing_check.csv --name v3-phrasing`,
   once. The check informed the choice, so this result is reported next to v2's as an optimistic estimate, not as
   a held-out measure.
5. Then [`failure_analysis.md`](failure_analysis.md) and the workbook's *Runs* sheet, which name English titles for
   the Arabic articles as the next candidate (v3), are updated with the failure analysis owner; the v3 rows go in
   *Results* with Run "v3"; and v3 is added to the app's settings panel.

## What each answer records

`Answer.to_record()` returns a JSON-ready dict: question, answer, status (`answered`, `declined`, `error`),
every tool call with arguments and result, unsupported numbers, tokens (prompt, output, thinking, total),
response time, number of model calls, busy-model retries, settings (including the prompt version) and time asked. The query log (F10) writes these records.

## Not covered here

Questions over the documents (F5) and the query log and settings display (F10) are separate components,
described in [`document_retrieval.md`](document_retrieval.md) and [`query_log_and_report.md`](query_log_and_report.md);
combined questions (F6) use the data tools above together with the document search. Follow-ups (F8) work through the history above; their evidence comes from the evaluation.
