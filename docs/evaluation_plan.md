# Evaluation plan and results (brief 7.1 – 7.5)

Lead: Eman Khamdan (test set and evaluation runs). Failure analysis and the v2 intervention: Abrar Alawadhi
([`failure_analysis.md`](failure_analysis.md)). This page sets out how PriceLens BH is evaluated: the test set,
the four configurations, the metrics, the order in which the runs were made, and the results.

All scores and answers are in the results workbook
[`results/IT8413 - Group Project Test Set and Results (G2).xlsx`](../results/IT8413%20-%20Group%20Project%20Test%20Set%20and%20Results%20%28G2%29.xlsx) (sheets *Test Set*, *Results*,
*Runs* and *Summary*). The run script is [`scripts/run_evaluation.py`](../scripts/run_evaluation.py).

## 1 · Test set (brief 7.1)

31 questions, written by the group from the approved proposal (Section 3), each with a ground-truth answer and
its source location (dataset and code, or document, article and page). Every ground truth was checked again
against Datasets 1 – 3 and the document passages before the final runs.

| Type | Development | Held-out | Total |
|---|---|---|---|
| Direct lookups (data) | 3 | 3 | 6 |
| Answerable only from the documents | 3 | 4 | 7 |
| Requiring information to be combined (data + documents) | 4 | 3 | 7 |
| Correct answer contradicts a common expectation | 3 | 2 | 5 |
| Not answerable from any of the sources (must be declined) | 3 | 3 | 6 |
| **Total** | **16** | **15** | **31** |

**Rules for the split.**
- The **16 development questions** were used to build and tune the tool: prompt wording, retrieval settings,
  the failure analysis on v1 and the choice of the v2 intervention.
- The **15 held-out questions** were not run, read into a prompt or used for any design decision before v2
  was frozen. They were run **once**, in the final evaluation, and are reported separately.
- Question 13 is a follow-up pair (F8): parts (a) and (b) are asked in one conversation and scored as one answer.

**Revision after the tutor's feedback (30/11/2026).** The tutor reviewed the set after the first final run and
asked for more variety: all five against-expectation answers were "No", most data questions targeted August 2026,
and some proposed additions overlapped existing questions. He advised rewriting development questions, keeping
the held-out questions that had already been run unchanged, and recording every corrected answer. So:

- **10 development questions were rewritten** (Q08, Q10, Q12, Q13, Q16, Q21, Q23, Q25, Q26, Q28). They now cover
  2019 – 2025 instead of August 2026, use the expenditure weights in a calculation (Q10), and the
  against-expectation answers are a comparison with figures (Q21), a split answer (Q23) and an open answer (Q25).
  Questions targeting August 2026 fell from 12 to 5, all held-out and unchanged.
- **No question was added and no held-out question was rewritten.** The composition above is unchanged.
- **Five answers were corrected** (Q01 source location, Q07, Q14, Q20, Q30). Q14's correction changes the answer:
  an advertiser is exempt only if it could not verify the technical information the supplier gave.
- **Three of the corrected answers belong to held-out questions (Q01, Q07, Q14).** They were corrected after the
  final runs, following the tutor's feedback. The held-out questions themselves were not changed and nothing was
  run again: their 28/11 answers were re-scored against the corrected answers.
- Every new or corrected answer was checked twice: figures computed with separate code and with the tool's own
  data functions, weights against Table 2.01, and law answers against the Official Gazette pages.
- The 10 rewritten questions were run in all four configurations on 30/11/2026 with the tool unchanged since
  28/11 (same code, same settings), and their 40 answers were scored. The other 21 questions were not run again.
- The 20 answers to the five corrected questions were re-scored against the corrected answers. Only one score
  changed: v1's Q14 went from correct to partially correct (see section 6).
- The old and new version of every changed question, answer and source location are in
  [`test_set_changes.csv`](../results/test_set_changes.csv).

**Rewording after the feedback of 06/12/2026.** The feedback asked for more formal wording in some test questions.
So:

- **8 development questions were reworded, wording only** (Q02, Q04, Q06, Q08, Q10, Q21, Q25, Q30): casual phrases
  ("at the till", "pulled … down", "wants to return") and the terms "month-on-month" and "year-on-year" (replaced
  by the months they mean) were changed. The meaning, ground truth, source location, type and split of each are
  unchanged; every change is in [`test_set_changes.csv`](../results/test_set_changes.csv), dated 06/12/2026
  (Q06 10/12/2026; Q04 and Q10 11/12/2026, after review). A document question also searches with its own words in
  v2, so the reworded document questions take no key word from their ground truth: Q04 says "at the checkout",
  not "at the point of payment"; Q06 avoids "within" and "request"; Q25 says "not faulty", not "defective". Apart
  from short words such as "on" and "not", the only ground-truth words they add are "may" (Q06) and the singular
  "instalment" (Q02, whose old wording had "instalments"). Step 2 below measures the effect on the search.
- **No held-out question was reworded**, following the tutor's advice of 30/11 to keep the held-out questions that
  had already been run unchanged. Q09 and Q14 therefore still say "year-on-year", and Q11 "year on year".
- **Re-run of the 8 questions** (status on 11/12/2026: not yet run), on the computer that holds `results/final/` and
  the built documents (README step 1b), in this order:
  1. Copy `results/final/` to `results/final-2026-11-30/`. It is not in git, so the copy is the only full record
     (tool calls, passages, tokens) of the answers to the old wording. Do not rebuild the documents first: the
     passages must be those of 28/11. If `results/final/` is missing, stop: step 3 adds to it, and the script
     refuses `--only` without it.
  2. `python -m scripts.compare_wording_retrieval` (retriever only, no model call): for Q02, Q04, Q06 and Q25 it
     shows where the passages that hold the answer rank for the old and the new wording. Keep its output with
     the results; it shows whether a change in an answer can come from the wording itself.
  3. `python -m scripts.run_evaluation all --only 2,4,6,8,10,21,25,30`. It replaces those 8 rows in
     `results/final/{control,baseline,v1,v2}.jsonl` and `.csv`, keeps the other 23, and writes
     `results/<run>_scores.csv` with every score column empty.
  4. In the workbook, replace the 32 rows of these questions in *Results* (Q02, Q04, Q06, Q08, Q10, Q21, Q25 and
     Q30 of each of the four runs; each `results/final/<run>.csv` has all 31 rows) with the new answers and score
     them, put the new wording in *Test Set*, and add the re-run date and commit to the *Runs* sheet. Once all
     32 are scored, `python -m scripts.scores_from_workbook all`.
  5. `python -m scripts.failure_analysis v1 --testset results/test_set.csv`, then the same for v2: they rewrite
     `results/v1_failures.csv` and `results/v2_failures.csv` from the new scores. Confirm each suggested category,
     then update Section 6, [`failure_analysis.md`](failure_analysis.md) and the README's figures, and commit
     them with the workbook.
  6. NotebookLM: the same 8 questions under the benchmark's conditions (benchmark owner), scored the same way.

  The figures in Section 6 are those of the 30/11 wording until steps 4 and 5 are done. The settings are those
  of 28/11, and v1 and v2 send exactly the prompt they were measured with (`tests/test_qa.py` pins its SHA-256).
  Two code changes since 28/11 lie on the answer path. The number check (`src/qa/numbers.py`, 04/12 and
  05/12/2026) now reads a number glued to a word in a passage ("for2.8%") and a year in a result key
  ("average_2023"), so it flags fewer correct numbers. The same function also lists the numbers that the
  calculate tool accepts (`known` in `src/qa/engine.py`), so a calculation on such a number is now carried out
  where on 28/11 it was refused: a re-run answer can differ for that reason as well as for the wording.
  `src/documents/prepare.py` (04/12/2026) only matters when the documents are rebuilt. The v3 draft's prompt
  choice in `src/qa/engine.py` gives v1 and v2 the same prompt (Section 7).

## 2 · Configurations (brief 7.2)

All configurations (the four, and the v3 draft) use the same model and settings, so the only difference is what
the model is given.

| Run | What the model gets | Settings |
|---|---|---|
| **Control** | The question exactly as asked. No system prompt, no data, no documents, no tools. | temperature 0; max output 1,024 tokens |
| **Baseline** | Plain prompting: answering rules (cite every statement, fixed refusal sentence) plus the full text of Docs 4 – 10 and of every dataset the question's source location names (Datasets 1 and 2 for unanswerable questions). No retrieval, no tools. | as control; `BASELINE_RULES` prompt |
| **v1** | The app (`src/qa/engine.py`): data tools over Datasets 1 – 3 and the document search tool (retrieval with citations). | as control; max 6 tool rounds; last 3 turns as context; top k 4; minimum similarity 0.40; follow 2026 amendments on; `SEARCH_QUESTION_TOO` off |
| **v2** | v1 with **one** change: the document search also searches with the user's own question. | as v1; `SEARCH_QUESTION_TOO` on |
| **v3 (draft)** | Not run. v2 with **one** change: one of the draft's two candidate prompt changes, `everyday-words` (rule 10) or `refusal-scope` (rule 9) ([`question_answering.md`](question_answering.md), "Everyday wording"), and only if v2's development and everyday-wording failures make its category the largest (Section 6). Then run on its own, development questions first, not part of `all`. Not offered in the app's settings panel. | as v2; v1 prompt plus the chosen change |

**Model:** Gemini 3.5 Flash-Lite (`gemini-3.5-flash-lite`) through the Gemini API (`google-genai`).
**Embeddings (v1, v2, and the v3 draft):** `paraphrase-multilingual-MiniLM-L12-v2` through fastembed, run locally.
**Date of the final runs:** 28/11/2026 (Bahrain time); the 10 rewritten development questions were run on
30/11/2026 with the same code and settings.

## 3 · Metrics (brief 7.3)

Each answer is scored by hand in the *Results* sheet against the ground truth. The Summary sheet computes the
rates per run, separately for development and held-out questions.

| Metric | Scored as | Rate reported |
|---|---|---|
| **Accuracy** | Correct / Partially correct / Incorrect | share of answers scored Correct |
| **Groundedness** | Grounded / Ungrounded / Not applicable (refusals) | share of applicable answers whose statements are supported by the cited source |
| **Refusal behaviour** | Answered an answerable question / Correct refusal / Declined an answerable question / Answered an unanswerable question | share of answers with the right behaviour (the first two) |
| **Completeness** | Complete / Partial / Not addressed | share of answers scored Complete |
| **Tokens** | input and output tokens, as reported by the API (thinking tokens counted as output) | mean per question |
| **Latency** | seconds from sending the question to the final answer, all tool rounds included | mean per question |
| **Cost** | (input tokens × input price + output tokens × output price) / 1,000,000 | USD per 1,000 questions |

**Partly declined answers.** An answer that declines one part of an answerable question and answers the rest
is scored *Declined an answerable question*, because the sources answer the part it refused. This includes an
answer that says a part the question asks for is not in the sources when it is. It applies to Control Q14,
Baseline Q04, Q12 and Q14, v1 Q03, Q05, Q07 and Q12, and v2 Q12. Its accuracy and completeness are scored on the
whole question as usual.

**Prices used:** USD 0.30 per 1M input tokens and USD 2.50 per 1M output tokens (Gemini 3.5 Flash-Lite, paid
tier, Standard requests), from Google's Gemini API pricing page, checked on 28 Nov 2026. The runs themselves
used the free tier; the paid price is used so that cost can be compared between configurations.

## 4 · Procedure

1. **Development runs of v1** on the development questions only (27/11/2026): `scripts/check_dev_answers.py`,
   `scripts/check_retrieval_dev.py`, `scripts/run_dev_documents.py`.
2. **Failure analysis of v1** on the development questions (brief 7.4), then **one intervention** aimed at the
   largest category (brief 7.5), with its expected effect written down before v2 was run
   ([`failure_analysis.md`](failure_analysis.md)).
3. **v2 measured on the development questions** (`scripts/compare_runs.py`) and then **frozen**: no setting or
   prompt of v1 or v2 changed after this point (`tests/test_qa.py` pins the prompt's SHA-256); the later code
   changes, including the one that can change a v1 or v2 answer (the numbers the calculate tool accepts), are in
   Section 7.
4. **Final evaluation:** control, baseline, v1 and v2 each run once on all 31 questions
   (`python -m scripts.run_evaluation all`). Questions that hit the free tier's per-minute limit were re-run on
   their own (`--only`) so that every row holds a real answer; no question was re-run to get a better score.
5. **Scoring** of the 124 answers in the *Results* sheet, with a reason for every score and a failure category
   for every failure. The scores were drafted with AI assistance (described in the generative AI statement in the project report) and
   reviewed by the group.
6. **Failure analysis repeated** on the v1 and v2 results of the full test set.

## 5 · Failure categories (brief 7.4)

A failure is any answer that is incorrect or partial, declines an answerable question, answers an unanswerable
one, or cites a source that does not support it. An answer that cites no source is ungrounded, so a correct
but uncited answer is also a failure (Control Q25). Each failure gets one category:

1. Retrieval returned the wrong passage
2. Retrieval returned the right passage, and the model did not use it
3. The question was ambiguous
4. The sources do not contain the answer
5. The calculation was wrong
6. Other cause (described in the Reasoning column)

For control and baseline there is no retrieval step. A baseline answer that declines although the needed text
was in its prompt is counted under category 2 ("the right text was given and the model did not use it").

## 6 · Results (final evaluation, 28/11/2026; rewritten questions 30/11/2026)

**Held-out questions (15), the measure that counts:**

| Run | Accuracy | Groundedness | Refusal behaviour | Completeness | Cost per 1,000 questions | Mean latency |
|---|---|---|---|---|---|---|
| Control | 20% | 0% | 53% | 20% | $0.68 | 3.5 s |
| Baseline | 80% | 100% | 80% | 80% | $71.28 | 43.7 s |
| v1 | 73% | 100% | 80% | 73% | $4.55 | 5.6 s |
| v2 | **87%** | 100% | 100% | **87%** | $4.33 | 4.8 s |

v1's held-out accuracy was 80% before Q14's ground truth was corrected (30/11). Its answer is unchanged; it states
as a fact that the agency could not verify the specifications, which the corrected answer makes a condition.

**Development questions (16, after the revision):**

| Run | Accuracy | Groundedness | Refusal behaviour | Completeness | Cost per 1,000 questions | Mean latency |
|---|---|---|---|---|---|---|
| Control | 13% | 0% | 63% | 13% | $0.84 | 1.7 s |
| Baseline | 63% | 100% | 81% | 63% | $78.38 | 47.5 s |
| v1 | **88%** | 100% | 94% | **88%** | $4.80 | 4.9 s |
| v2 | 81% | 100% | 88% | 81% | $4.38 | 5.4 s |

**Failures per category (all 31 questions):**

| Category | Control | Baseline | v1 | v2 |
|---|---|---|---|---|
| Retrieval returned the wrong passage | – | – | 5 | 3 |
| Right passage, model did not use it | – | 7 | – | 2 |
| The calculation was wrong | – | 2 | – | – |
| Other cause | 27 | – | 1 | – |
| **Total** | **27** | **9** | **6** | **5** |

**What the results show.**
- **The control** answers from general knowledge: mostly generic or non-Bahraini rules and no figures from the
  datasets, so nothing it says is grounded in our sources.
- **Training-data exposure (brief 4.3).** The control answered only **1 of the 25 answerable questions**
  correctly (Q25, a general consumer-rights point) and gave **no correct figure** from the datasets. Its other
  4 correct scores are refusals of unanswerable questions, where it cited its knowledge cutoff rather than the
  sources, and it answered two unanswerable ones with figures that are in none of the sources (Q16, Q20). So the model had not memorised our
  sources: a correct answer from v1 or v2 comes from the tool's retrieval and computation, not from training data.
- **The baseline** gets most document questions right, but it struggles with calculations on the long tables in
  its prompt: it declined Q10 and the data part of Q14, and on Q13 and Q21 it gave the index values but not the
  size of the change. Placing every source in the prompt makes it about 16 – 18 times as expensive as v1 and v2,
  and about 8 – 10 times as slow.
- **v1 and v2** decline every unanswerable question correctly and never answer one, because the data tools
  return "not in the sources" instead of a guess. Their remaining failures are mostly retrieval: the needed
  passage was not among those returned.
- **v2 vs v1** on held-out questions: 13 vs 11 correct. v2 fixed Q05 and Q07 and lost Q01; on Q14 v2 states the
  exemption as a condition and v1 does not. On the development set v1 leads by one question (14 vs 13): both
  miss the shop's own return policy in Q25 (that passage was not retrieved) and part of Q12 (v1 did not retrieve
  the release's note on the +1.7%; v2 misread the collection frequency on p. 8), and v2 again declined Q02
  although the right passage was retrieved. With 15 held-out questions one question is 6.7 points, so the gain
  is small, and part of the change between runs is run-to-run variation (see
  [`failure_analysis.md`](failure_analysis.md)).
- **Next candidate (v3).** It aims at the largest category among v2's failures on the development material only:
  the 16 development questions (after the re-run of Section 1) and the everyday-wording check below. Held-out
  failures are not counted, so no held-out question guides v3 (brief 7.1), in the same way as v1's development
  failures chose v2. On the 30/11 scores v2's development failures were 2 "right passage, and the model did not
  use it" (Q02, Q12) and 1 "wrong passage" (Q25, where Executive Regulation Art. 14, an Arabic article, scores
  below the 0.40 minimum for English queries). If "wrong passage" is the largest, the candidate is an English
  title for each Arabic article, for the search ([`failure_analysis.md`](failure_analysis.md)).
- **Everyday-wording check (feedback of 06/12/2026, status on 11/12/2026: not yet run).** The feedback asked for
  answers that generalise to broader questions and other wordings. Before any further intervention, the frozen v2
  is run on 10 development questions asked in everyday words
  ([`phrasing_check.csv`](../results/phrasing_check.csv): P08 – P30, each with the ground truth, type and source
  location of the development question it is based on) with
  `python -m scripts.run_evaluation v2 --testset results/phrasing_check.csv --name v2-phrasing`. The answers are
  scored in a sheet of their own (their Run label is `v2-phrasing`, so the *Summary* sheet never counts them as
  v2), and their failures are put in brief 7.4's categories by hand. v3 then aims at the largest category of the
  development material ([`question_answering.md`](question_answering.md), "Everyday wording", step 3): the v3
  draft's `everyday-words` change if that is "Other: everyday word not matched to its category", its
  `refusal-scope` change if it is "The sources do not contain the answer", English titles if it is "Retrieval
  returned the wrong passage", and a change still to be designed for any other category. A tie is decided by the
  group and recorded. The check covers other wordings only: it has no broad questions with more than one reading
  and no dates relative to today ("last year"), because 10 of the 15 held-out questions name 2025 or 2026, so the
  broader-questions half of the feedback is not measured. Either way the check is reported as the evidence on
  the feedback.

## 7 · Limits of this evaluation

- 31 questions is a small set: each held-out question moves a rate by 6.7 points.
- Answers were scored by the group with AI assistance, not by independent judges.
- Even at temperature 0 the model does not always give the same answer twice (for example the way it cites).
  Each question was scored on one run. A repeat on 03/12/2026 (development questions only; 5 fresh conversations
  each in v1 and v2, same settings) showed how much this matters:
  - Q04: complete (MO 14/2008 Art. 1–3) in 2 of 4 v1 answers and 0 of 5 v2 answers, against "complete" in the
    scored runs. Art. 1 was cited only when its passage (D8-A1) was retrieved: v1 2 of 5, v2 0 of 5.
  - Q12: the release's p. 4 note on the education change was missed in 9 of 9 answers, because its passage
    (D9-P4-w1) was not retrieved in any run; "collected annually" was missed in 6 of 9, although the passage that
    says it (D9-P8-w1) was retrieved every time. This matches the scored "partially correct".
  - 2 of the 20 runs stopped on the free-tier limit (429). Five runs per version is a small sample, so the rates
    are rough; the scores in Section 6 are unchanged.
- Costs use the published paid price on 28 Nov 2026; prices change.
- v1 and v2 were run on the answering features (F4 – F8) on 28/11/2026 (rewritten development questions on
  30/11/2026). The report export (F9) and the query log and settings display (F10) were added afterwards. They
  record, show and export answers and do not change how an answer is produced (that change left the answer path in
  `src/qa/engine.py` and `src/documents/` untouched, and `tests/test_report_and_log.py` checks that choosing v2
  changes one question only), so the v1 and v2 results stand. On 06/12, 10/12 and 11/12/2026 a v3 draft was
  added: `src/qa/engine.py` now takes the prompt of the settings version (`src/qa/settings.py` `PROMPT_VERSIONS`),
  `src/qa/prompts.py` holds two candidate changes of which v3 would use one (`V3_ASPECT`, unset), and
  `src/documents/settings.py` has a v3 entry with v2's values. v1 and v2 still send exactly the prompt they were
  measured with: `tests/test_qa.py` pins its SHA-256 with and without the document rules, and
  `tests/test_documents_qa.py` checks what v1 and v2 send. The number check (`src/qa/numbers.py`) changed on 04/12
  and 05/12/2026 so that fewer correct numbers are flagged. The same function also lists the numbers that the
  calculate tool accepts (`known` in `src/qa/engine.py`), so a calculation on a number glued to a word in a
  passage ("for2.8%"), or on a year in a result key ("average_2023"), is now carried out where on 28/11 it was
  refused. The 28/11 and 30/11 results stand as measured, but a re-run answer can differ from them for this
  reason as well as for the wording. `src/documents/prepare.py` changed on 04/12/2026 (a document that fails to prepare no longer keeps its
  old text); it only matters when the documents are rebuilt. The runs also kept for every answer the record
  that F10 now logs: `scripts/run_evaluation.py` saved each answer's full record (question, answer, citations,
  passages, tool calls, tokens, response time and every setting, including the v1/v2 one) in
  `results/final/<run>.jsonl`. The brief defines v1 as the tool with all 10 features, so this is recorded here.

## 8 · Reproducing the runs

See [Evaluation](../README.md#-evaluation-and-benchmark) in the README. The full answer records
(`results/final/*.jsonl`) quote MOIC document text and are kept out of the repository; the answers and scores
are in the results workbook.
