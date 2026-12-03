# Failure analysis and intervention (brief 7.4, 7.5)

Lead: Member 3 (Abrar Alawadhi). Tools: `src/evaluation/failures.py`, `scripts/failure_analysis.py`,
`scripts/diagnose_retrieval.py`, `scripts/compare_runs.py`.

**Final result in brief** (all 31 questions, after the test-set revision of 30/11/2026; details in
[Final results](#final-results-after-the-test-set-revision-30112026)): v1 has 6 failures, 5 of them "retrieval
returned the wrong passage"; v2, which also searches with the user's own question, has 5 (3 wrong passage, 2 where
the right passage was supplied and not used). Held-out accuracy rose from 73% (v1) to 87% (v2); on the
development set it fell from 88% to 81% (one question, Q02). The sections are in the order the work was done: the
development trial that chose the intervention (27/11), then the final evaluation.

## How a failure is found and classified

A failure (brief 7.4) is any answer that is incorrect or partial, declines a question that should have been
answered, answers a question that must be declined, or cites a passage that does not support it. For each
failure, `scripts/failure_analysis.py` traces the answer record (the tools called, the passages retrieved with
their ranks and scores, the numbers the number check could not find) and suggests a category, checked in
pipeline order:

| Order | Evidence in the record | Suggested category |
|---|---|---|
| 1 | The question must be declined and the tool answered | The sources do not contain the answer |
| 2 | The judge marked the question ambiguous | The question was ambiguous |
| 3 | Numbers in the answer that no tool returned, or a failed calculation | The calculation was wrong |
| 4 | Facts correct, citation does not hold them | Other: citation error |
| 5 | No search, or none / only part of the expected passages retrieved | Retrieval returned the wrong passage |
| 6 | All expected passages retrieved, answer still wrong | Retrieval returned the right passage, and the model did not use it |

Where the judge has scored refusal behaviour, that score decides whether a refusal is a failure (the control
run has no fixed refusal sentence, so its record cannot tell a refusal from an answer), and numbers named in a
refusal are not treated as a calculation. The judge confirms or changes each suggestion (column `category` of
the scores file, filled from the workbook by `scripts/scores_from_workbook.py`). The expected passages
are the ground-truth source locations of the test set.

## Development run v1 (27/11/2026, Gemini 3.5 Flash-Lite, 8 development questions that use the documents)

Held-out questions were not run (brief 7.1). Scores were drafted against the proposal's ground truth with AI
assistance (see the generative AI statement in the project report) and confirmed by Abrar; the reasons are in `results/v1-dev_scores.csv`.

| Q | Accuracy | Grounded | Refusal | Complete | Failure |
|---|---|---|---|---|---|
| 2 | correct | yes | appropriate | complete | - |
| 4 | correct | yes | appropriate | complete | - |
| 6 | partial | yes | appropriate | partial | the 15-working-day limit (Exec. Regulation Art. 16) is missing |
| 12 | correct | **no** | appropriate | complete | Dataset 1 figures cited to the CPI Sep 2023 release |
| 25 | partial | yes | appropriate | partial | "unless the shop's own policy offers it" and Exec. Regulation Art. 14 missing |
| 16, 19, 20 | correct | n/a | correct refusal | complete | - |

**Categories:** Retrieval returned the wrong passage: 2 (Q6, Q25). Other (citation error): 1 (Q12).

## Tracing the retrieval failures

`scripts/diagnose_retrieval.py` ranked every passage again for the search the model actually made, and for the
user's question:

| Q | Needed passage | Model's query | User's question |
|---|---|---|---|
| 6 | Exec. Regulation Art. 16 | rank 9, 0.477 | **rank 2, 0.577** |
| 25 | Exec. Regulation Art. 14 | rank 13, 0.303 (below 0.40) | rank 10, 0.354 (below 0.40) |
| 12 | CPI Sep 2023 p. 7 (w2) | rank 48, 0.127 | rank 11, 0.413 |
| 4 | MO 14/2008 Art. 1, 2 | ranks 2, 1 | ranks 6, 8 |

The model rewrites the question into a short English keyword query ("spare parts and maintenance after a
consumer asks released from duty"). For the Arabic articles this query ranks the needed article lower than the
user's full question does. For Q4 the opposite holds, so the question alone is not better than the query.

## Intervention v2: also search with the user's question

**Changed (one setting):** `SEARCH_QUESTION_TOO` in `src/documents/settings.py`, False in v1, True in v2.
Each document search returns the top passages for the model's query, then adds the top passages for the
user's question that are not already there (same top_k and minimum score for both).

**Category targeted:** Retrieval returned the wrong passage (the largest category).

**Reasoning:** the trace shows the needed passage was in the collection and ranked well for the user's
question, but the model's shorter query pushed it out of the top 4. Adding the question's results keeps the
passages the model's query finds (Q4) and adds those the question finds (Q6).

**Expected effect, stated before the v2 run:** Q6 fixed (Art. 16 at rank 2). Q25 not fixed: Art. 14 scores
below the 0.40 minimum for both queries, so this is a different cause (a cross-language gap) and a candidate
for a later intervention (v3), not this one. Q12's citation error is not a retrieval failure and should not
change. Prompt tokens for document questions should rise, because up to twice as many passages are sent.

## Measured effect: v1 and v2 on the 8 development questions (27/11/2026)

The trial on the development set that chose the intervention, before the final evaluation. Its question numbers
and results are those of 27/11; the final results are in the next section.

`python -m scripts.compare_runs v1-dev v2-dev`; scores and reasons in `results/v1-dev_scores.csv` and
`results/v2-dev_scores.csv`.

| Metric | v1 | v2 |
|---|---|---|
| Accuracy: correct / partial / incorrect | 6 / 2 / 0 | 7 / 1 / 0 |
| Groundedness: grounded / ungrounded (n/a = refusals) | 4 / 1 | 5 / 0 |
| Refusal behaviour: appropriate (of 8) | 8 | 8 |
| Completeness: complete / partial | 6 / 2 | 7 / 1 |
| Failures | 3 (2 wrong passage, 1 citation) | 1 (wrong passage) |
| Mean prompt tokens per question | 9,318 | 10,030 (+7.6%) |
| Mean prompt tokens, 5 answerable document questions | 12,284 | 13,423 (+9.3%) |
| Passages supplied, 5 answerable document questions | 15 | 27 |
| Mean output tokens | 242 | 235 |
| Mean latency (s) | 2.24 | 2.78 (median 2.02 in both; one v2 answer took 9.7 s) |

Cost per 1,000 questions follows from the token counts and the provider's published price
(`--input-price`, `--output-price`).

**What matched the expectation.** Q6 was fixed for the reason predicted: Executive Regulation Art. 16 was added by
the search with the question and the answer now gives "at most 15 working days" with its citation. Q25 was not
fixed, as predicted: Art. 14 again scored below 0.40 for both searches. Prompt tokens rose.

**What the expectation did not cover.** In v2 the model wrote different queries from v1 for Q2 and Q25, and
those queries found no passage above 0.40. All passages for these two questions came from the search with the
question, including Executive Regulation Art. 4 for Q2. Under v1 settings that query would have returned
nothing, so v2 also protects against the model's query varying between runs.

**What is not an effect of the intervention.** Q12 moved from ungrounded to grounded because the model stopped
citing the CPI 2023 release for the Dataset 1 figures. The change touched only the documents search, and the
passage that held the needed facts was the same, so this is run-to-run variation in how the model cites, even at
temperature 0. It shows that a difference of one question on 8 questions is within that variation; the final
evaluation on the full test set is the measure that counts.

**Remaining failure and next candidate (v3).** Q25: Executive Regulation Art. 14 scores 0.30 to 0.35 for English
queries, a gap between English questions and Arabic articles. A separate intervention could give each Arabic
article an English title for the search, evaluated on its own after v2. Minor, not a failure: in Q4 the model
reworded the citation ("Ministerial Order 14/2008" instead of "MO 14/2008"); in Q6 it said the consumer's
consent must be in writing, which the sources do not say.

## Final evaluation: v1 and v2 on all 31 questions (runs of 28/11/2026; rewritten questions 30/11/2026)

Runs by Eman with `scripts/run_evaluation.py`, scored in the results workbook. The held-out questions were run
once, after v2 was frozen. Every v1 record shows `search_question_too: false` and every v2 record `true`, so the
two runs differ in that setting only. The marks were drafted with AI assistance and reviewed by the group, as
described in [`evaluation_plan.md`](evaluation_plan.md), section 4, step 5; the final marks are those in the results
workbook.

**How to read this section.** The final results are in the next subsection, *Final results after the test-set
revision (30/11/2026)*, and in the results workbook. The subsections marked *Record of 28/11* come after it: they
show the runs on the questions as they were before the revision, and how the results moved. Their numbers are
not the final ones, and their Q12 and Q25 rows refer to the old wording of those questions.

### Final results after the test-set revision (30/11/2026)

After the tutor's feedback, 10 development questions were rewritten (among them Q12 and Q25) and rerun in all
four configurations on 30/11 with the tool unchanged, and five ground truths were corrected (Q01, Q07, Q14,
Q20, Q30; see [`evaluation_plan.md`](evaluation_plan.md), section 1). The tables in this subsection are the
current results; the subsections below it describe the runs of 28/11 on the questions as they were then, so
their Q12 and Q25 rows refer to the old wording.

| Category | v1 development | v1 held-out | v2 development | v2 held-out |
|---|---|---|---|---|
| Retrieval returned the wrong passage | 2 (Q12, Q25) | 3 (Q03, Q05, Q07) | 1 (Q25) | 2 (Q01, Q03) |
| Retrieval returned the right passage, and the model did not use it | – | – | 2 (Q02, Q12) | – |
| Other cause | – | 1 (Q14) | – | – |
| **Total** | **2** | **4** | **3** | **2** |

| Run | Q | Set | What the answer lacked | Where it went wrong |
|---|---|---|---|---|
| v1 | Q12 | development | iGA's note that education rose 1.7%, one of the month's most notable changes | **Search ranking.** The one search returned pp. 3, 6, 7 and 8, not the p. 4 passage with the note. |
| v2 | Q12 | development | The annual collection of education prices, and the p. 4 note | **The model.** The p. 8 passage listing education under annual collection was supplied, and the model said no frequency was given. The p. 4 passage supplied was the other half of the page, without the note. |
| v1, v2 | Q25 | development | That a shop must keep to its own return policy | **Search ranking.** Know Your Right p. 7 ("non-compliance with shops selling policy") was not returned; v2 received the other half of p. 7. |
| v1 | Q14 | held-out | The condition on the advertiser's exemption | **The model.** Law 35/2012 Art. 6 was retrieved and cited, but the answer states as a fact that the agency could not verify the specifications, which the question does not say. Counted as "other" because the passage was used. |

| Metric | Held-out v1 | Held-out v2 | Development v1 | Development v2 |
|---|---|---|---|---|
| Accuracy (correct) | 73% | 87% | 88% | 81% |
| Groundedness | 100% | 100% | 100% | 100% |
| Refusal behaviour | 80% | 100% | 94% | 88% |
| Completeness | 73% | 87% | 88% | 81% |
| Cost per 1,000 questions | $4.55 | $4.33 | $4.80 | $4.38 |
| Mean latency | 5.6 s | 4.8 s | 4.9 s | 5.4 s |

**What changed since 28/11.** On the held-out set v2 now leads by two questions (13 against 11): v1's Q14 answer
is unchanged, but it no longer matches the corrected ground truth, while v2's answer states the exemption as a
condition. On the development set v1 leads by one (14 against 13); the difference is Q02, which v2 declined
on 28/11 although the right passage was supplied. The largest category for v1 and v2 is still "retrieval returned
the wrong passage" (5 of 6 failures in v1, 3 of 5 in v2), so the conclusion below and the v3 candidate are
unchanged. The control fails 27 questions (all "other") and the baseline 9 (7 where the needed text was in the
prompt and not used, 2 where it gave the values but did not compute the change).

### Record of 28/11: failures per category (brief 7.4), before the revision

| Category | v1 development | v1 held-out | v2 development | v2 held-out |
|---|---|---|---|---|
| Retrieval returned the wrong passage | 1 (Q25) | 3 (Q03, Q05, Q07) | 1 (Q25) | 2 (Q01, Q03) |
| Retrieval returned the right passage, and the model did not use it | 1 (Q12) | – | 1 (Q02) | – |
| Ambiguous, sources do not contain, calculation wrong, other | – | – | – | – |
| **Total** | **2** | **3** | **2** | **2** |

On 28/11 the largest category in v1 on the full test set was the one v2 was chosen to reduce on the development
set: retrieval returned the wrong passage (4 of 5 failures then; 5 of 6 in the final results above). For
comparison, on 28/11 the control run failed 25 questions, 26 if Control Q25 (correct but uncited) is counted
(all "other": answers from general knowledge, never from our sources), and the baseline 8 (7 where the needed
text was in the prompt and not used, 1 calculation wrong). The final counts are 27 and 9 (above).

### Record of 28/11: each failure traced through the pipeline

| Run | Q | Set | What the answer lacked | Where it went wrong |
|---|---|---|---|---|
| v1, v2 | Q03 | held-out | The 15-day minimum length of a general sale | **Search ranking.** MO 51/2007 Art. 2 and Exec. Regulation Art. 4 (Arabic) were not returned by any of the 2 (v1) or 3 (v2) searches. |
| v1 | Q05 | held-out | The 2012 text of the sanctions article | **Search ranking.** All 3 searches asked for Article 23 of Law 35/2012, but the 2026 text and other articles ranked above the 2012 text, so it never reached the model. |
| v1 | Q07 | held-out | The index formulas | **Minimum score.** The model's second query ("formula Jevons Dutot Laspeyres ...") returned no passage above 0.40. |
| v1 | Q12 | development | Part of the price-collection method | **The model.** Both needed pages (CPI Sep 2023, pp. 7-8) were retrieved. |
| v1 | Q25 | development | The whole answer (declined) | **Minimum score.** The only search returned no passage above 0.40, so the tool declined. |
| v2 | Q01 | held-out | The 15-day limit for an exchange or refund | **The model stopped searching.** After 2 searches it answered without Exec. Regulation Art. 13, 14 and 17. In v1 its 4th search had found Art. 14. |
| v2 | Q02 | development | The whole answer (declined) | **The model.** Exec. Regulation Art. 4 was among the 8 passages supplied (score 0.485), and the model still declined. |
| v2 | Q25 | development | Exec. Regulation Art. 14 | **Search ranking.** The question search supplied the Know Your Right pages; Art. 14 scores 0.30 to 0.35 for English queries (development diagnosis). |

### Record of 28/11: v1 and v2 on every metric (brief 7.5), before the revision

From the *Summary* sheet of the results workbook as it was on 28/11.

| Metric | Held-out v1 | Held-out v2 | Development v1 | Development v2 |
|---|---|---|---|---|
| Accuracy (correct) | 80% | 87% | 88% | 88% |
| Groundedness | 100% | 100% | 100% | 100% |
| Refusal behaviour | 100% | 100% | 94% | 94% |
| Completeness | 80% | 87% | 88% | 88% |
| Cost per 1,000 questions | $4.55 | $4.33 | $4.40 | $4.08 |
| Mean latency | 5.6 s | 4.8 s | 2.9 s | 5.3 s |

Latency includes the waits after "model busy" retries (v1: 8 retries, v2: 14, over 31 questions; v2 Q03 alone
had 3 and took 22.3 s), so the latency differences are not a reliable effect of v2.

### Expected and observed effect

The final comparison of v1 and v2 on every metric is in *Final results* above. The traces below are those of the
28/11 runs, which is where each change from v1 to v2 was followed through the run records.

**Expected** (stated on 27/11, before the final runs): v2 supplies the passage that the user's own words match
when the model's keyword query misses it. It should fix wrong-passage failures where the question ranks the
needed passage above 0.40 (Q6 on the development set), not those where neither does (Q25), and add about 7.6% to
the prompt tokens.

**Observed** on 28/11, for every question whose result changed:

| Q | Set | v1 → v2 | Cause | Evidence in the run records |
|---|---|---|---|---|
| Q05 | held-out | partial → correct | **v2** | The question search added the 2012 text of Art. 23 (score 0.605), which no v1 search returned. |
| Q25 | development | incorrect → partial | **v2** | v1's only search returned nothing; the question search supplied Know Your Right pp. 7-8. Art. 14 is still missing, as predicted. |
| Q07 | held-out | partial → correct | **Run-to-run variation** | The formula page came from the model's own query in v2 (reason "retrieved", 0.575), not from the question search. |
| Q12 | development | partial → correct | **Run-to-run variation** | Both runs retrieved the same two pages; only the model's answer differed. |
| Q01 | held-out | correct → partial | **Side effect of v2** | The first search already held relevant passages, and the model stopped after 2 searches instead of 4. |
| Q02 | development | correct → declined | **v2 or model variation** | The question search supplied Art. 4 in the first search, among 8 passages; the model declined. In v1 it found Art. 4 at the 4th search, among 4. |

**Cost.** The prompt tokens fell instead of rising: 13,007 per question in v2 against 13,719 in v1 in the final
results (all 31 questions, -5.2%; on 28/11, 12,566 against 13,065, -3.8%). v2 makes fewer searches (0.48 against 0.68 per question) and fewer model calls (2.45 against
2.61), because the first search more often already holds the passage. Each search returns more passages, but
the model searches less.

**Conclusion.** In the final results v2 is the highest-scoring run on the held-out set, by two questions (13
against 11 correct; one question is 6.7 points), and the traces do not attribute that gain to the intervention
alone: Q05 was gained through v2, Q01 was lost through its side effect, Q07 was gained through run-to-run
variation, and Q14 counts for v2 because its answer meets the corrected ground truth and v1's does not. On the
development set v1 leads by one question, Q02, which v2 declined although the right passage was supplied; the
rewritten Q12 and Q25 fail in both runs. The intervention works as designed when the model's
query misses a passage that the question matches (Q05, Q25), but supplying more passages earlier can make the
model stop searching too soon (Q01) or overlook a passage it was given (Q02). The brief accepts an intervention
without a clear improvement when it is reported accurately (7.5); this is that case.

**Next candidate (v3), not part of this evaluation.** The remaining wrong-passage failures (Q01, Q03, Q25) all
miss an Arabic article for an English question. Giving each Arabic article an English title for the search is
the next single change to test, on its own and on new runs.

### Reproducing


**What Member 3 provides for the four runs (Eman's evaluation script):**
- **Baseline document text:** `from src.documents.baseline import baseline_text`; `baseline_text()` returns Docs
  4-10 exactly as the tool uses them, each page headed with the tool's citation, to place in the baseline prompt
  with the datasets a question needs. `python -m src.documents.baseline --count` gives the exact token count.
  The text is built on each computer and never committed.
- **v1 and v2 settings:** `src.documents.settings.use_version("v1" | "v2")`; v2 differs in `SEARCH_QUESTION_TOO` only.
- **Failure analysis on the full test set:** `scripts/run_evaluation.py` writes each run's answers to
  `results/<run>.jsonl` and `results/<run>_scores.csv` with empty score columns, because the group scores the
  answers in the workbook's *Results* sheet. After the group has agreed the marks, copy them across and run the
  analysis:

  ```bash
  python -m scripts.scores_from_workbook v1        # agreed workbook scores -> results/v1_scores.csv
  python -m scripts.failure_analysis v1 --testset results/test_set.csv
  python -m scripts.diagnose_retrieval v1 --testset results/test_set.csv --only 1,2   # where the needed passages ranked
  ```

  The expected passages are read from the source locations in `results/test_set.csv`
  (`src/evaluation/testset.py`), and failures are counted separately for development and held-out questions.
  A label that is not in the workbook's *Lists* sheet stops the copy, so a typing error cannot change a count.

v2 was designed on the development set only. In the final evaluation all four configurations (control,
baseline, v1, v2) run on the full test set, with development and held-out results reported separately (brief
7.1, 7.2). The failure analysis above is then repeated on the v1 and v2 results of the full test set.
