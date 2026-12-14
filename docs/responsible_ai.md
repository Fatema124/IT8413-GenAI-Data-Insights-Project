# Responsible AI use and impact (brief Section 9)

Lead: Member 3 (Abrar Alawadhi); support: Fatema Alashiri (revised proposal, allocation table).
This assessment is about PriceLens BH **as built**: Gemini 3.5 Flash-Lite calling 13 data tools and a document
search over Docs 4-10, used by a consumer affairs department that answers ministers, journalists and members of
the public. Evidence comes from the development runs of 27/11/2026 and from the final evaluation on all 31 test
questions (runs of 28/11 and 30/11/2026, scored in the results workbook; see `docs/evaluation_plan.md` and
`docs/failure_analysis.md`). PriceLens BH runs on members' computers and, for data questions, as a live app on
Streamlit Community Cloud (pricelens-bh.streamlit.app). Three enhancements support it: a query log kept in a database
(`docs/enhancement_query_store.md`), a weekly check of the published data (`docs/enhancement_refresh.md`) and a
one-page brief for managers (`docs/enhancement_brief.md`).

## 1. Potential harm

| Who relies on the answer | What a wrong or ungrounded answer could do | How serious |
|---|---|---|
| A consumer asking about their rights | Miss a deadline or a right. In the v1 development run the tool said spare parts must be provided for "a reasonable period" and left out the legal maximum of 15 working days (Q6). A consumer could wait too long or accept a refusal. | High for the individual: money lost, a complaint filed too late |
| A shop owner asking what the law requires | Follow an old rule. Law 35/2012 was amended by Law 28/2026, and the Ministry's guidance (2016) predates it. Relying on the 2012 text of the sanctions article (Article 23, replaced in 2026) would understate today's sanctions. | High: fines, closure |
| A minister or analyst | A wrong inflation figure or ranking could steer attention to the wrong category of spending. | Medium to high: a policy decision |
| A journalist | A figure the group computed could be quoted as an official iGA statistic. | Medium: public misinformation |

**Design features that limit this exposure (all in the current build):**
- **The model never calculates in its head.** Every figure comes from a data tool (`get_series`, `get_change`,
  `calculate`), and a number check after the answer flags any number that no tool returned (`verified` in the log).
  In the development runs no answer contained an unsupported number.
- **Every document statement carries a citation** in the form "Executive Regulation (MD 66/2014), Article 16
  (p. 18)", and the app shows the full passages used under each answer, so the reader can check the source.
- **Fixed refusal.** When the sources do not hold the answer, the tool says "This is not available in the sources."
  In the final evaluation v1 and v2 declined all 6 questions that must be declined (a CPI forecast, the cause of a
  2026 price rise, complaint numbers, a food group by nationality, a shop's milk price, the CPI in 2009). Refusal
  behaviour on the 15 held-out questions was 100% for v2 and 80% for v1, against 53% for the control (the model
  alone) and 80% for the baseline. v1's three misses were answers that said part of what was asked is not in the
  sources when it is (Q03, Q05, Q07); the group scores these as declining an answerable question. The control
  answered two unanswerable questions with figures found in none of the sources.
- **Amendments are linked.** A 2012 article changed by Law 28/2026 is always delivered with the 2026 text, and
  the prompt tells the model to use the text in force. The 2016 guidance carries a note that it predates the law.
- **Computed figures are labelled** as the group's own calculation from iGA's index numbers, not official
  figures (licence clause 3.3b).
- **The failure analysis is part of the tool.** Every answer is logged with the passages it saw, so a wrong
  answer can be traced (`scripts/failure_analysis.py`). This is how the missing 15-working-day rule was found
  and fixed in v2.
- **The record of use is kept and reviewed.** Every question and answer asked on the live app is stored in the
  group's database (enhancement 1), so a wrong answer found later can still be traced after the app restarts
  (0 of 10 test questions survived a restart without the database, 10 of 10 with it). A weekly check
  (enhancement 2) reports when iGA publishes new or revised data, so the app's figures cannot go out of date
  unnoticed.

**Remaining exposure.** On the 15 held-out questions v2 answered 87% correctly and v1 73%. Every answer v2 gave
was supported by its cited passage (groundedness 100%); so was every answer of v1 except one correct answer that
cites no source (Q09, groundedness 92%). The errors that remain are
omissions, not invented facts, and they are the kind that cost a consumer a deadline: the two held-out answers v2
got only partly right both left out a time limit, the 15 days to return a faulty product (Q01) and the 15-day
minimum length of a sale (Q03), because the Arabic article holding it was not retrieved. On the development
questions v2 also left out a shop's duty to keep to its own return policy (Q25), said the sources give no
collection frequency for education prices although the retrieved passage gives it (Q12), named only one of the
two duties of Ministerial Order 14/2008 (Q04), gave a correct figure without a citation (Q10), and once slightly
overstated a rule (it said the consumer's consent must be in writing, Q06). An answer that looks
complete can therefore still miss a condition, which is why limits 1 and 2 below ask users to check the cited
article. On the live app the documents are not loaded, because the publishers' terms do not allow uploading them,
so it answers from the data only. Questions about consumer rights must be asked on a member's computer, where the
document search runs (limit 10).

## 2. Bias in the sources

What the published data does not record, and how it shows in answers:

- **Only national figures and a nationality split.** The CPI is national; Dataset 2 splits it only into Bahraini
  and non-Bahraini households, only for the 12 divisions and only from May 2019. There are no figures by
  governorate, income level, household size or age. The tool therefore cannot say how prices changed for
  low-income families, pensioners or a particular area, and it declines such questions (development Q16).
  A user may still read a national average as if it applied to everyone.
- **One basket for everyone.** The weights come from the Household Income and Expenditure Survey 2014/2015
  (CPI release, p. 6), and iGA publishes one national basket, with no weights by nationality. A household whose
  spending differs from the average, for example one that spends a larger share on food or rent, experiences a
  different inflation rate from the one the tool reports.
- **The only explanation is from 2023.** The September 2023 release is the latest published explanation of price
  movements. The tool can show that prices rose in 2026 but cannot say why, and it is instructed never to apply
  the 2023 reasons to other months.
- **Language.** Four of the seven documents are only in Arabic, and the English law is an unofficial translation
  (the Arabic text prevails). The search model matches English questions to Arabic articles less well: in the
  development runs, the Arabic article holding the answer ranked 9th for Q6 and scored below the cut-off for
  Q25, while English passages ranked first. In the final evaluation both held-out wrong-passage failures of v2
  (Q01, Q03) were Arabic articles that the search did not return (Executive Regulation Art. 4, 13, 14 and 17,
  and Ministerial Order 51/2007 Art. 2). Rules that exist only in Arabic are therefore more likely to be
  missed. The tool also answers in English only, which disadvantages Arabic-speaking members of the public.
- **What is not recorded at all.** There are no prices of individual products or shops, no forecasts, and no
  complaint statistics. The tool declines these questions rather than estimate.

## 3. Data governance

| Stage | Where it runs | Terms | Why appropriate |
|---|---|---|---|
| Data preparation (Datasets 1-3) | Locally, on the user's computer (pandas) | Datasets 1-2: Bahrain Open Government Data License (v1.1, checked 03/12/2026); Dataset 3: iGA website Terms of Use | Public statistics. The licence allows use in applications with the set statement, the extraction date and a label on our own analysis, which the app shows. |
| Document preparation and search (Docs 4-10) | Locally: OCR, passages and the multilingual search model (fastembed, about 0.22 GB, no API) | MOIC and iGA website Terms of Use: no republishing without permission | The files and their text are used only inside the tool, are not committed to the public repository (`data/documents/` and `results/*.jsonl` are git-ignored) and are submitted on Moodle, as the tutor advised. |
| Answering (Gemini) | Google's servers, outside Bahrain, through the Gemini API with free-tier keys from Google AI Studio | Gemini API Additional Terms of Service (effective 23 March 2026, checked 1 December 2026) | What is sent: the user's question, the tool results (published aggregate index numbers) and the retrieved passages of public laws and releases (4 per search in v1, up to 8 in v2, plus linked 2026 amendments). None of this is personal data. Under the free tier ("Unpaid Services"), Google uses the content submitted and the responses to provide, improve and develop its products and machine-learning technologies, and human reviewers may read, annotate and process the input and output after it is disconnected from the account and API key. The terms say not to submit sensitive, confidential or personal information, so users must not type personal information into the question box (see Limits of use). The stricter rules for the European Economic Area, Switzerland and the UK do not apply in Bahrain. A paid tier would be required before handling any non-public material. |
| The live app | Streamlit Community Cloud (pricelens-bh.streamlit.app); Streamlit's documentation says all Community Cloud apps are hosted in the United States | Streamlit Terms of Use (Snowflake, last updated November 2025, checked 04/12/2026), which cover Community Cloud. They allow Community Cloud only for personal, non-commercial use, forbid apps that process sensitive personal information, and require users to be 18 or older. | Runs the code and the public Datasets 1-2. Dataset 3 is fetched from iGA's website when the app starts and is used only inside the app, as on a member's computer. The documents are not uploaded, so questions over them run only on members' computers and in the demonstration. Appropriate for a coursework demonstration on a free service; a department would need its own hosting, because the terms do not allow business use. |
| Credentials | `.streamlit/secrets.toml` on each computer; the app's Secrets on Streamlit Community Cloud (the Gemini API key and the database address) | | Git-ignored; no key or password in the repository or its history. The weekly check on GitHub uses only the short-lived token GitHub gives each run. |
| Query log (F10) | `logs/queries.jsonl` on each computer (with `logs/queries.db`, SQLite, when no database address is set), and the group's PostgreSQL database on Neon (AWS US East) for the live app (enhancement 1) | Neon Terms of Service (Databricks, last updated 14 October 2026, checked 04/12/2026) | Holds each question and answer with its citations, settings, tokens and response time, to analyse how the tool is used. When documents are used on a member's computer, the stored record also includes the passages used; it stays private to the group and is never published. The Ask tab tells users that questions are stored and asks them not to type personal information; the analysis of the record shows totals only, never the questions; only the group holds the database address. `logs/` is git-ignored. The record is kept until the marks are released; then the Neon project and the local logs are deleted. |
| Evaluation runs | Locally, as files | | Hold questions, answers and the passages used. Because they contain document text, the raw run files (`results/*.jsonl`, `results/final/`) stay out of the repository and only the scores are committed. |
| Weekly data check (enhancement 2) | GitHub Actions, on GitHub's servers | Datasets 1-2: Bahrain Open Government Data License (v1.1) | Downloads only the public Datasets 1-2 from data.gov.bh, compares them with `data/raw/` and reports what changed in a GitHub issue. It changes no file and holds no secret. Its first live run (3 December 2026) found October 2026 and opened issue #2, which stays open on purpose: when a new version is published, the check adds a comment there instead of opening a new issue every week. The group keeps the app on data to August 2026 so the evaluation stays valid. |
| One-page brief for managers (enhancement 3) | In the user's browser, as a downloaded file | Datasets 1-2: Bahrain Open Government Data License (v1.1); MOIC and iGA website Terms of Use | It is the page most likely to be sent outside the department, so it carries the licence statement and the label on our own analysis word for word, cites the documents without quoting them, and keeps the app's warning word for word when a number was not produced by its calculations. It is built from the report's own functions, with no model call. |

**Where questions go.** On the live app a question is processed outside Bahrain at three points: Streamlit's
servers in the United States, which run the app; Google's servers, for the answer; and the group's database in
the United States, for the record. All are designed to hold no personal data: the Ask tab asks users not to type
any, the analysis of the record shows totals only, and only the group holds the database address. A department using the tool
with real complaints would first need to check the Personal Data Protection Law (Law No. 30 of 2018), which the
data licence names in clause 4, before storing questions outside Bahrain. Licence clause 3.2 asks users of the
data to respect privacy, avoid discrimination and ensure transparency; sections 1-3 of this assessment are how the
group meets it.

## 4. Societal and environmental impact

**At the department's scale.** The department receives a continuous stream of requests from ministers,
journalists and the public. A tool that answers in seconds with citations could shorten response times and make
answers more consistent. The risks grow with scale: staff and the public may trust a fluent answer without
opening the cited passage (automation bias), and one systematic error, such as an out-of-date rule, would be
repeated in every answer until it is found. The query log, now kept in a database, and the failure analysis allow
such errors to be found. `python -m scripts.analyse_query_log` makes a regular review quick, but
someone must still do it, for example once a week. The tool supports analysts; it does not replace a legal opinion or
the Consumer Protection Directorate's own decisions.

**Computational resources (measured).** In the final evaluation a question used on average about 13,200 tokens
with v2 and 13,900 with v1, against about 248,500 for the baseline, which pastes every source into the prompt (all
31 questions, results workbook). In the development runs a declined question used about 4,400 tokens, a document
question 10,000 and a combined data and document question 23,000 to 27,000. The v2 change added about 7.6% to the
prompt tokens in the development runs, while in the final evaluation v2 used about 5% fewer input tokens than v1
(13,007 against 13,719 per question). At 1,000 questions a day, that is roughly 13 million tokens a day processed
in Google's data centres, plus a small local embedding model that runs on a normal CPU. Each question also makes
1 to 4 model calls. The free tier's limit of 500 requests a day per project would not cover the department's
volume, so a paid tier would be needed. At the paid price ($0.30 input and $2.50 output per 1M tokens, checked
28/11/2026), 1,000 held-out questions cost $4.33 with v2 and $4.55 with v1, against $71.28 with the baseline,
about 16 times more. At 1,000 questions a day, v2 would cost about $1,580 a year. Ways to reduce the footprint:
answer repeated questions from the log, keep top_k small, and use the smallest model that keeps accuracy, which
is why Flash-Lite was chosen. The enhancements add little. Each answer makes one database write (median 372 ms
on the live app, done in the background, so the answer waits 0.07 ms), the weekly check is one GitHub Actions
run a week that downloads two CSV files (4.4 s in its first live run), and the one-page brief is built from
figures already computed, with no model call.

## 5. Limits of use: instructions for users

1. **Do not use PriceLens BH as legal advice.** For a dispute, a complaint or a penalty, check the cited article
   in the official Arabic text and contact the Consumer Protection Directorate.
2. **Always open "Document passages used"** and check that the cited passage says what the answer says before
   you act on it or quote it.
3. **Do not quote a percentage change from the tool as an official iGA figure.** The tool computes changes from
   iGA's index numbers; official figures are in iGA's own releases.
4. **Do not use the tool for one region, income group or household type.** The figures are national averages
   (and Bahraini / non-Bahraini by division from May 2019 only).
5. **Do not use it for prices of specific products or shops, for forecasts, or for causes of price changes after
   September 2023.** The sources do not contain them.
6. **Treat the 2016 "Know Your Right" guidance as background only.** Where it differs from Law 28/2026 or the
   Executive Regulation, the law applies.
7. **Do not type personal information** (names, ID numbers, phone numbers, complaint details) into the question
   box. Questions are sent to Google's servers and stored in the group's database, in the United States, to
   analyse how the tool is used.
8. **The data end in August 2026** (CPI) and the documents are the versions listed in `docs/sources.md`. Later
   changes to prices or laws are not covered. iGA has since published later months (October 2026, found by the
   weekly check on 3 December 2026); the app keeps August 2026 so that the evaluation stays valid.
9. **If the answer says "This is not available in the sources", do not rephrase the question to force an
   answer.** Usually the refusal is the correct result. If you believe the documents do cover the question (the
   tool once declined a question whose answer it had been given, Q02, and in five answers said that one part of
   the question was not covered when it was), look up the article yourself or ask an analyst.
10. **On the live app, ask only about the CPI data.** The law and guidance documents are not uploaded there, so
    questions about consumer rights must be asked on a member's computer.
