# Vendor benchmark: PriceLens BH v2 and NotebookLM

Group G2 · Governance and Transparency: Abrar Alawadhi · Control, Cost, Quality and Speed: Fatema Alashiri

The vendor application is Google NotebookLM, run on the same 31 test questions as PriceLens BH (brief section 8).
Each answer and its scores are in the Results sheet of the
[group workbook](../results/IT8413%20-%20Group%20Project%20Test%20Set%20and%20Results%20%28G2%29.xlsx),
rows 126-156. "Results row" below means a row of that sheet.

## Why NotebookLM

The brief asks for a complete application built by a vendor, which every member can use at no cost, run on the
same questions and scored on the same measures (section 8). The group chose NotebookLM because it meets these
conditions and does the same job as our tool:

- **It is free for every member.** Each member used the free plan with her own Google account.
- **It answers from the sources it is given.** It was built for the same task as PriceLens BH: questions over a
  set of documents and data, with each answer tied to the uploaded files. A general chat assistant also answers
  from what it already knows, so it would test a different thing.
- **It cites the passage it used.** Each citation opens the passage, so groundedness can be scored exactly as for
  our tool, and its refusals can be judged by the same rule.
- **It takes all 10 of our sources** (3 datasets and 7 documents): the CSV datasets, the CPI tables (as a Google
  Sheet) and the PDF documents, including the Arabic ones, so both tools answer from the same material. Dataset 1
  had to go in as two files, so the notebook holds 11 files (see Control).
- **It comes from the same provider as our model.** Google runs both NotebookLM and the Gemini API, so the
  governance comparison sets two Google services side by side.

This makes the comparison a fair test of the trade-off the brief asks about: building our own tool against using a
ready-made one.

## Control

PriceLens BH lets the group decide how every answer is produced and repeat it. With NotebookLM the group decides
little more than which files go in.

**What the group can set.** In PriceLens BH the group chose the model (Gemini 3.5 Flash-Lite), the temperature (0),
the instructions, the tools that compute every number in code, and the search settings. v1 and v2 differ in one
search setting, and the settings are recorded with every answer in the query log. NotebookLM offers a chat style
and a response length (Configure Chat), which we left at their defaults, but not the model or its version, the
temperature, the search settings or tools for calculations.

**Fitting the data to the tool.** PriceLens BH reads the original files. NotebookLM did not take them as they were:
Dataset 1 was over its size limit as one file, so it went in as two files split by year (2017-2021 and 2022-2026,
the same rows), and Dataset 3 had to be converted from .xlsx to a Google Sheet. The usage limit (see Cost) also
meant each member ran her questions in her own account, in an identical notebook of the same 10 sources (11 files,
with Dataset 1 in two parts).

**Fixing and repeating.** When PriceLens BH failed, the group traced the cause and changed one setting: v2 raised
held-out accuracy from 73% to 87%, and its results were then frozen so the runs can be repeated. With NotebookLM the
group can change only the files and the chat style, Google can change the model without notice, and the same
question can behave differently: the first attempt at Q16 gave no answer after 7 minutes, and the second answered
it correctly.

## Cost

PriceLens BH costs a little per question. NotebookLM is free but capped, and its cost per question cannot be
measured.

**Per question.** At the paid Gemini 3.5 Flash-Lite price (USD 0.30 per million input tokens, USD 2.50 per million
output tokens), 1,000 held-out questions cost USD 4.33 with v2, about 13,000 input and 180 output tokens per
question. NotebookLM shows no token counts, so the Summary sheet has no cost for it. On the free plan each question
costs nothing.

**Limits.** Google lists 50 chat queries a day on the free plan, but Fatema's account warned it was almost at its
limit at Q23 and stopped one query later, after 12 benchmark queries in one evening. Her 17 questions therefore took two
days, and Abrar ran her 14 in her own account. PriceLens BH has no limit of its own: the Gemini API free tier allows
500 requests a day per project, and the paid tier charges per token with no daily cap.

**At the department's scale.** At 1,000 questions a day, v2 would cost about USD 1,580 a year
([responsible_ai.md](responsible_ai.md)). The free NotebookLM plan could not serve that. Google's paid plans give
"5x or more" queries; Google AI Pro costs USD 19.99 a month per user (US price), and third-party guides put its chat
limit at about 500 a day, so the department would need at least two paid accounts, about USD 480 a year. That is
cheaper in money, but staff would type each question into NotebookLM's own page, apart from the dashboard, and
Google does not publish the limits as fixed numbers.

## Quality

On the held-out questions the two are level on accuracy, but they fail in different ways.

**Held-out (15 questions).** Accuracy, groundedness and completeness are the same for both: 86.7%, 100% and 86.7%.
Refusal behaviour is 100% for v2 and 93.3% for NotebookLM, which answered Q17 although the sources give no causes,
presenting the sub-groups that rose most as what drove the rise.

**Development (16 questions, after the re-run of the 8 reworded questions on 11/12/2026).** NotebookLM scores
higher on accuracy and completeness (87.5% against 81.3%), the same on refusal behaviour (93.8% each), and
slightly lower on groundedness (91.7% against 92.3%). On the reworded Q30 it declined, saying the datasets hold no
expenditure weights, although Dataset 3 gives them; on the first wording it had answered correctly. PriceLens BH
was developed on these questions, so the held-out set is the fairer comparison.

**How each fails.** Five of v2's six failures are retrieval: the search missed the passage (Q01, Q03, Q04, Q25) or
the model did not use it (Q12). The sixth, Q10, is correct but cites no source, because get_contributions returns
none. Two of NotebookLM's five are retrieval (Q04, and Q30 on its reworded wording). The other three come from the
model itself: it added a cause that no source gives (lockdowns, Q13), treated a condition of the law as a fact (Q14,
the same mistake as v1), and gave causes it did not have (Q17). With figures it was strong: it read iGA's ready-made
tables in Dataset 3 where they existed (Q08, Q21, Q26), averaged 24 months of Dataset 1 correctly (Q22), and
answered all three parts of Q12, which the baseline, v1 and v2 each answered only in part.

## Speed

PriceLens BH answers about eight times faster.

**Response time.** On the held-out questions v2 took 4.8 seconds on average (median 2.5 s), measured by the app from
sending the question to the full answer. NotebookLM took 39.8 seconds (median 29.4 s), timed with a stopwatch over
the same span. Across all 31 questions the averages were 6.2 s and 48.2 s.

**Slow answers.** Six NotebookLM answers took over a minute (Q09, Q10, Q14, Q17, Q22 and Q30), the longest Q30 at
246 seconds, and the first attempt at Q16 gave nothing after 7 minutes. v2's slowest answer took 30 seconds (Q08).

**How fair the timing is.** A stopwatch adds about a second of error either way, far too little to explain the gap.
Both times cover the same span, from sending the question to the end of the answer.

## Governance

PriceLens BH sends Google only extracts, under looser free-tier terms. NotebookLM receives every file whole, under
terms that rule out training unless feedback is sent, but the group cannot apply its own data rules there.

**Where the data is processed.** PriceLens BH keeps the datasets, the documents and the search index on the user's
computer. Only the question, the tool results and the retrieved passages (4 per search in v1, up to 8 in v2) go to
the Gemini API on Google's servers. NotebookLM processes everything on Google's servers: all 10 sources (11 files) were
uploaded whole to members' personal Google accounts, and Dataset 3 also passed through Google Drive to become a
Google Sheet. This compares the runs made on a member's computer. On the live app, PriceLens BH itself runs on
Streamlit's servers in the United States, with Datasets 1-2 but without the documents, and each question and answer
is stored in the group's database on Neon (AWS US East); see `responsible_ai.md`, section 3.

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
the next question, and the citations went with it, so the cited files of 14 questions (Q02-Q07, Q15-Q20, Q25,
Q30) were not recorded. When Q16 ran for 7 minutes without an answer, nothing on screen showed why. Neither path shows the
model's reasoning: NotebookLM has no view of it, and PriceLens BH counts the model's thinking tokens but does not
display the thoughts. (Since 16 December 2026, after this comparison, PriceLens BH shows Gemini's own summary of its
thinking with each answer: see [question_answering.md](question_answering.md), step 6.)

## Our choice: PriceLens BH v2

The group chose PriceLens BH v2. On the held-out questions the two are equally accurate, so the choice rests on the
other criteria, and v2 is ahead on four of them.

| Criterion | Ahead | In short |
|---|---|---|
| Quality | Level | Held-out accuracy 86.7% for both; refusal behaviour 100% for v2 and 93.3% for NotebookLM |
| Speed | PriceLens BH | 4.8 s against 39.8 s per held-out answer, about eight times faster |
| Control | PriceLens BH | The group sets the model, temperature, tools and search, and can trace, fix and repeat a run |
| Transparency | PriceLens BH | Every tool call, retrieved passage and setting is shown and logged |
| Governance | PriceLens BH | Only extracts leave the computer, and the group's data rules are applied |
| Cost | NotebookLM at low volume | Free, but a free account stopped after 12 questions; the department's volume needs paid accounts |

**Answers the department can stand behind.** The department answers the public, so every figure must be traceable
to iGA's data and every legal point to the law. v2 computes each figure in code, labels it as its own calculation
and shows the passages and tool calls behind it. NotebookLM's figures were correct, but it does not show how it
reached them, and three of its five failures came from the model itself: a cause no source gives (Q13), a condition
of the law treated as a fact (Q14) and causes it did not have (Q17). The group could not have seen these coming or
fixed them.

**A system the group can fix.** When v2 failed, the group traced each failure to retrieval and changed one setting,
which raised held-out accuracy from 73% to 87%. With NotebookLM the only things the group can change are the files
and the chat style, and Google can change the model at any time.

**Fast enough to use, and no daily cap.** v2 answers in seconds and has no limit of its own; NotebookLM took about
40 seconds an answer, and a free account stopped after 12 questions.

**What NotebookLM does better.** It costs nothing at low volume, it read iGA's ready-made tables directly (Q08, Q21,
Q26), and it answered all three parts of Q12, which v2 answered only in part. That points to v2's remaining
weakness, retrieval, as the place to improve PriceLens BH next.

## Evidence for Governance and Transparency

Terms pages were checked on 1 December 2026.

| Claim | Evidence |
|---|---|
| What PriceLens BH sends to Gemini, and what stays local | [responsible_ai.md](responsible_ai.md), section 3 (Data governance) |
| Gemini API free-tier terms | [Gemini API Additional Terms of Service](https://ai.google.dev/gemini-api/terms), effective 23 March 2026 |
| NotebookLM terms, training and feedback | [Learn about NotebookLM](https://support.google.com/notebooklm/answer/16164461) and [What happens when you send feedback](https://support.google.com/notebooklm/answer/17004255) |
| 10 sources (11 files) uploaded whole; Dataset 3 through Google Drive | The group's NotebookLM setup (benchmark method in the report) |
| September 2026 rows dropped by our pipeline | [data_pipeline.md](data_pipeline.md), section 3.1 (95 rows: 69 in Dataset 1, 26 in Dataset 2) |
| Each calculation labelled as the app's own | [src/qa/engine.py](../src/qa/engine.py), line 106; Bahrain Open Government Data License (v1.0 and v1.1), clause 3.3(b) |
| NotebookLM quoted September 2026 (Q15) and gave its own changes (Q17) | Results rows 140 and 142, column O |
| Web search offers | Results row 144, column O (Q19); the first Q01 attempt, made before the sources were added |
| Citations with passages, tool-call steps, number warning, model, time and tokens | [src/dashboard/ask.py](../src/dashboard/ask.py) (answer display); [query_log_and_report.md](query_log_and_report.md) (query log fields) |
| v2's held-out Q01 and Q03 traced to Arabic articles | [responsible_ai.md](responsible_ai.md) (language bullet); [results/v2_failures.csv](../results/v2_failures.csv) |
| Q04 failure category inferred | Results row 129, columns N and O |
| 14 questions without recorded citations | Results rows 127-132, 140-145, 150 and 155, column F |
| Q16 ran 7 minutes without an answer | Results row 141, column O |
| Thinking tokens counted, thoughts not shown | [src/qa/engine.py](../src/qa/engine.py), lines 274 and 367 |

## Evidence for Control, Cost, Quality and Speed

Prices and plan pages were checked on 2 December 2026.

| Claim | Evidence |
|---|---|
| Model, temperature and settings recorded with each answer | [src/qa/settings.py](../src/qa/settings.py); [query_log_and_report.md](query_log_and_report.md) |
| v1 and v2 differ in one search setting | [src/documents/settings.py](../src/documents/settings.py) (`SEARCH_QUESTION_TOO`); [evaluation_plan.md](evaluation_plan.md) |
| NotebookLM offers only a chat style and a response length | [Use chat in NotebookLM](https://support.google.com/notebooklm/answer/16179559) (Configure Chat) |
| Google updates NotebookLM's model on its own schedule | [Notebookcheck: update brings the latest Gemini models to NotebookLM](https://www.notebookcheck.net/Update-makes-Google-s-NotebookLM-significantly-more-powerful-and-enables-role-playing-games.1153548.0.html) |
| Dataset 1 split by year; Dataset 3 converted to a Google Sheet | The group's NotebookLM setup; [Add sources](https://support.google.com/gemininotebook/answer/16215270) (supported types; Google Sheets up to 100k tokens) |
| Each member's own account; sharing does not change limits | [Upgrade NotebookLM](https://support.google.com/notebooklm/answer/16213268) ("Sharing a notebook does not change limits for any collaborator"; paid plans "5x or more" queries) |
| v2 held-out accuracy 73% to 87% | Summary sheet, held-out rows; [failure_analysis.md](failure_analysis.md) |
| Q16: no answer after 7 minutes on the first attempt | Results row 141, column O |
| Paid Gemini price and v2 cost per 1,000 questions | [evaluation_plan.md](evaluation_plan.md), section 3 (Prices used); Summary sheet, column H |
| v2 cost at 1,000 questions a day; Gemini API free tier of 500 requests a day | [responsible_ai.md](responsible_ai.md) (At the department's scale) |
| Free plan: 50 chat queries a day | [NotebookLM FAQ](https://support.google.com/notebooklm/answer/16269187) |
| Usage limit reached after 12 benchmark queries | Fatema's NotebookLM session, 1 December 2026 (warning at Q23, limit one query later) |
| Google AI Pro at USD 19.99 a month (US) | [9to5Google: Google AI Pro and Ultra features](https://9to5google.com/2026/01/16/google-ai-pro-ultra-features/) |
| About 500 chats a day on Google AI Pro (third-party) | [fast.io: NotebookLM message limits](https://fast.io/resources/notebooklm-message-limit/) |
| Accuracy, groundedness, refusal, completeness and times | Summary sheet, rows 10-26; Results rows 95-125 (v2) and 126-156 (NotebookLM) |
| v2's six failures and their categories | Results rows 95, 97, 98, 104, 106 and 119, column N |
| NotebookLM's five failures (Q04, Q13, Q14, Q17, Q30) | Results rows 129, 138, 139, 142 and 155, columns N and O |
| Ready-made tables (Q08, Q21, Q26), 24-month average (Q22), Q12 in full | Results rows 133, 146, 151, 147 and 137, column O; Q12 for the baseline, v1 and v2 in rows 44, 75 and 106 |
| Slowest answers (NotebookLM Q30 246 s; v2 at most 30 s) | Results column M |
