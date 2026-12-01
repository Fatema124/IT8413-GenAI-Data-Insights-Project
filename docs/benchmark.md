# Vendor benchmark: PriceLens BH v2 and NotebookLM

Group G2 · Governance and Transparency: Abrar Alawadhi · Control, Cost, Quality and Speed: Fatema Alashiri

The vendor application is Google NotebookLM, run on the same 31 test questions as PriceLens BH (brief section 8).
Each answer and its scores are in the Results sheet of the
[group workbook](../results/IT8413%20-%20Group%20Project%20Test%20Set%20and%20Results%20%28G2%29.xlsx),
rows 126-156. "Results row" below means a row of that sheet.

## Control, Cost, Quality and Speed

Fatema Alashiri adds these four criteria here.

## Governance

PriceLens BH sends Google only extracts, under looser free-tier terms. NotebookLM receives every file whole, under
terms that rule out training unless feedback is sent, but the group cannot apply its own data rules there.

**Where the data is processed.** PriceLens BH keeps the datasets, the documents and the search index on the user's
computer. Only the question, the tool results and the retrieved passages (4 per search in v1, up to 8 in v2) go to
the Gemini API on Google's servers. NotebookLM processes everything on Google's servers: all 11 source files were
uploaded whole to members' personal Google accounts, and Dataset 3 also passed through Google Drive to become a
Google Sheet.

**Whose terms apply.** PriceLens BH falls under the Gemini API Additional Terms of Service (effective 23 March
2026). On the free tier these let Google use the content to improve its products and let human reviewers read it.
NotebookLM on a personal account falls under the Google Terms of Service and Privacy Policy. Google states that
uploads, questions and answers are not used for training unless the user sends feedback, which reviewers may read
and keep for up to 3 years; no member sent feedback.

**Assurances about handling.** All the material is public and the notebooks were never shared, so the MOIC and iGA
terms against republishing were kept on both paths. Beyond that, only PriceLens BH applies the group's data rules.
It drops the September 2026 rows outside the proposal's period, and it labels each calculation as its own, as
clause 3.3(b) of the Bahrain Open Government Data License requires. NotebookLM read the raw files: it quoted
September 2026 figures (Q15) and gave its own changes, such as Meat +19.41% in Q17, without marking them as not
iGA's. It also offered twice to search the web (Q01, Q19), which the group declined because it would mix outside
sources into the answers.

## Transparency

Every step of a PriceLens BH answer can be inspected. NotebookLM shows the passages it cites, but not how it reached
the answer.

**Passages retrieved.** Under each PriceLens BH answer the app shows its citations with the passage text, and the
query log records the rank and score of every retrieved passage. This is how v2's two held-out wrong-passage
failures (Q01, Q03) were traced to Arabic articles that the search did not return. NotebookLM's numbered citations
open the quoted passage, which made grounding quick to check, but it does not show which passages it searched and
left out. For Q04 it never named Ministerial Order 14/2008 and gave the wrong penalty; the failure category we
recorded (retrieval returned the wrong passage) is an inference that could not be confirmed.

**Computations run.** PriceLens BH lists every tool call with its arguments and the figures it returned, and it
warns when an answer holds a number the app did not compute. NotebookLM gives figures without the calculation
behind them, so we checked them by hand against Datasets 1 and 2 (Q15, Q17).

**Reasoning and run details.** PriceLens BH shows the model name, response time and tokens with each answer, and
its settings panel lists every v1 and v2 setting. NotebookLM shows no model name, token count or response time; we
timed it with a stopwatch. It also keeps no run record of its own: the benchmark method deleted each chat before
the next question, and the citations went with it, so the cited files of 12 questions (Q03-Q07, Q15-Q20, Q25) were
not recorded. When Q16 ran for 7 minutes without an answer, nothing on screen showed why. Neither path shows the
model's reasoning: NotebookLM has no view of it, and PriceLens BH counts the model's thinking tokens but does not
display the thoughts.

## Evidence for Governance and Transparency

Terms pages were checked on 1 December 2026.

| Claim | Evidence |
|---|---|
| What PriceLens BH sends to Gemini, and what stays local | [responsible_ai.md](responsible_ai.md), section 3 (Data governance) |
| Gemini API free-tier terms | [Gemini API Additional Terms of Service](https://ai.google.dev/gemini-api/terms), effective 23 March 2026 |
| NotebookLM terms, training and feedback | [Learn about NotebookLM](https://support.google.com/notebooklm/answer/16164461) and [What happens when you send feedback](https://support.google.com/notebooklm/answer/17004255) |
| 11 files uploaded whole; Dataset 3 through Google Drive | The group's NotebookLM setup (benchmark method in the report) |
| September 2026 rows dropped by our pipeline | [data_pipeline.md](data_pipeline.md), section 3.1 (95 rows: 69 in Dataset 1, 26 in Dataset 2) |
| Each calculation labelled as the app's own | [src/qa/engine.py](../src/qa/engine.py), line 106; Bahrain Open Government Data License v1.0, clause 3.3(b) |
| NotebookLM quoted September 2026 (Q15) and gave its own changes (Q17) | Results rows 140 and 142, column O |
| Web search offers | Results row 144, column O (Q19); the first Q01 attempt, made before the sources were added |
| Citations with passages, tool-call steps, number warning, model, time and tokens | [src/dashboard/ask.py](../src/dashboard/ask.py) (answer display); [query_log_and_report.md](query_log_and_report.md) (query log fields) |
| v2's held-out Q01 and Q03 traced to Arabic articles | [responsible_ai.md](responsible_ai.md) (language bullet); [results/v2_failures.csv](../results/v2_failures.csv) |
| Q04 failure category inferred | Results row 129, columns N and O |
| 12 questions without recorded citations | Results rows 128-132, 140-145 and 150, column F |
| Q16 ran 7 minutes without an answer | Results row 141, column O |
| Thinking tokens counted, thoughts not shown | [src/qa/engine.py](../src/qa/engine.py), lines 274 and 367 |
