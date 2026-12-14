"""The final evaluation (brief 7.2): the four configurations on the FULL test set, and the
everyday-wording check (docs/question_answering.md, "Everyday wording").

    python -m scripts.run_evaluation control
    python -m scripts.run_evaluation baseline
    python -m scripts.run_evaluation v1
    python -m scripts.run_evaluation v2
    python -m scripts.run_evaluation all            # the four, one after the other

Options:
--only 2,13,26   re-run some questions: their rows are replaced in the output, the others are kept.
                 Every id must be in the question file. On the test set the configuration's full run
                 (results/final/<run>.jsonl) must be there, so that the output keeps every other row.
--split development | held-out   only that part of the question file, with the same merge as --only.
                 With --only, every id must be in that part.
--testset <file> --name <configuration>-<label>   another question file, written to files of its own.
                 The name is lower case, starts with the configuration and a hyphen, and is not the
                 name of a scored development run (v1-dev, v2-dev). The test set itself always writes
                 the configuration's own files, so --name is refused with it. A --name run may not hold
                 held-out questions (brief 7.1):
    python -m scripts.run_evaluation v2 --testset results/phrasing_check.csv --name v2-phrasing
--rerun-held-out   needed to run again a held-out question whose answer the output already holds:
                 held-out questions are run once (brief 7.1).

v3 is a draft for a possible second intervention (docs/question_answering.md, "Everyday wording"): one of
the candidate changes in src/qa/prompts.py (two prompt changes, or "tool-sources"), run only once
V3_ASPECT names the one chosen. v4 is a draft for a third: v3 with temperature 1.0 instead of 0
(src/qa/settings.py TEMPERATURES). Neither is part of "all". On the test set their development and held-out
questions are run in separate steps, the held-out ones only after every development question has an answer
that is not a run error (and the version has been frozen); v4 only after v3's development questions:
    python -m scripts.run_evaluation v3 --split development
    python -m scripts.run_evaluation v3 --split held-out
    python -m scripts.run_evaluation v4 --split development
    python -m scripts.run_evaluation v4 --split held-out

Configurations (brief 7.2):
- control:  the model on its own. The question exactly as asked, no system prompt, no data,
            documents, retrieval or tools.
- baseline: plain prompting. Docs 4-10 as text (src/documents/baseline.py, the same pages and
            citations the tool uses) plus the full text of every dataset the question's source
            location names (all of Datasets 1-2 for unanswerable questions) go into the prompt;
            no retrieval and no tools.
- v1 / v2:  the tool (src/qa/engine.py with the document tool), retrieval settings v1 or v2
            (src/documents/settings.py, one setting differs).
- v3:       draft (not run): v2's settings with the one change V3_ASPECT names (src/qa/prompts.py).
- v4:       draft (not run): v3 with temperature 1.0 instead of 0.

Every configuration uses the same model, and the same temperature (0) except the v4 draft
(src/qa/settings.py). Question 13 is a
follow-up pair (F8): (a) and (b) are asked in one session and recorded as one answer.

Writes results/final/<out>.jsonl (full record per question, kept out of git because it quotes MOIC
text) and results/final/<out>.csv (one row per question in the column order of the Results sheet),
where <out> is the configuration or the --name. A --name output is labelled with that name in the Run
column, so its rows cannot be counted as the configuration's own in the workbook.
Also writes results/<out>.jsonl and results/<out>_scores.csv in the format of
scripts/run_dev_documents.py, so that after scoring
`python -m scripts.failure_analysis v1 --testset results/test_set.csv` runs on the full test set.
The score columns of results/<out>_scores.csv are written empty on every run (also with --only), so
after the group has scored the new answers, run `python -m scripts.scores_from_workbook <run>` again.
Held-out questions are run here, so run the test set only for the final evaluation.
Before any model call the script stops if a configuration other than the control would find the
documents unbuilt (README step 1b), so no quota is spent on a run that cannot finish.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
from pathlib import Path

from scripts.run_dev_documents import api_key
from src.evaluation.testset import load_items
from src.pipeline import config
from src.qa import settings

RESULTS = config.REPO_ROOT / "results"
OUT = RESULTS / "final"
TEST_SET = RESULTS / "test_set.csv"                     # the test set (the default question file)
RUNS = ("control", "baseline", "v1", "v2")             # the four configurations ("all")
EXTRA_RUNS = ("v3", "v4")                                # later interventions, each run on its own, in order
RUN_LABEL = {"control": "Control", "baseline": "Baseline", "v1": "v1", "v2": "v2", "v3": "v3", "v4": "v4"}
SPLITS = ("all", "development", "held-out")
NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")                # lower case, digits, single hyphens
RESERVED_NAMES = ("v1-dev", "v2-dev")                     # scored development runs (scripts/run_dev_documents.py)
SET_LABEL = {"development": "Development", "held-out": "Held-out"}
# Free tier: per-minute token limits are hit by the long baseline prompts, so wait longer.
WAITS_S = (5, 20, 60, 90)

BASELINE_RULES = f"""Answer the question using only the source text below. After each statement, cite
the source in square brackets as it is labelled in the text (for example [Executive Regulation
(MD 66/2014), p. 18] or [Dataset 1, code 04.5, 2026-08]). If the sources do not contain the answer,
reply with exactly: "{settings.NOT_AVAILABLE_SENTENCE}" and say briefly what is missing."""


# ------------------------------------------------------------------ helpers
def qid_label(qid: str) -> str:
    """'5' -> 'Q05'; an id that does not start with a number (a check set's 'P08') is kept as it is."""
    m = re.match(r"\d+", qid)
    return f"Q{int(m.group()):02d}" if m else qid


def split_followup(question: str) -> list[str]:
    """'... (a) first? (b) second?' -> ['first?', 'second?']; any other question -> [question]."""
    m = re.search(r"\(a\)\s*(.+?)\s*\(b\)\s*(.+)$", question)
    return [m.group(1).strip(), m.group(2).strip()] if m else [question]


def generate(client, contents, config_):
    for attempt in range(len(WAITS_S) + 1):
        try:
            return client.models.generate_content(model=settings.MODEL, contents=contents, config=config_)
        except Exception as exc:
            if getattr(exc, "code", None) not in settings.RETRY_CODES or attempt == len(WAITS_S):
                raise
            time.sleep(WAITS_S[attempt])


def usage(response) -> tuple[int, int]:
    u = getattr(response, "usage_metadata", None)
    if u is None:
        return 0, 0
    out = (getattr(u, "candidates_token_count", 0) or 0) + (getattr(u, "thoughts_token_count", 0) or 0)
    return getattr(u, "prompt_token_count", 0) or 0, out


def text_of(response) -> str:
    try:
        parts = response.candidates[0].content.parts or []
    except (AttributeError, IndexError, TypeError):
        return ""
    return "".join(p.text for p in parts if getattr(p, "text", None) and not getattr(p, "thought", False)).strip()


# ------------------------------------------------------------------ baseline sources
def dataset_text(key: str) -> str:
    if key in ("D1", "D2"):
        path = config.RAW_DIR / config.RAW_FILES[key]
        return f"=== Dataset {key[1]}: {path.name} ===\n" + path.read_text(encoding="utf-8-sig")
    import pandas as pd
    path = config.RAW_DIR / config.RAW_FILES["D3"]
    sheets = [s for s in (config.D3_WEIGHTS_SHEET, config.D3_HISTORY_SHEET) if s]
    body = [f"--- sheet: {s} ---\n" + pd.read_excel(path, sheet_name=s, header=None).dropna(how="all")
            .to_csv(index=False, header=False) for s in sheets]
    return f"=== Dataset 3: {path.name} ===\n" + "\n".join(body)


def datasets_for(location: str, must_decline: bool) -> list[str]:
    if must_decline:
        return ["D1", "D2"]
    return [f"D{n}" for n in sorted(set(re.findall(r"Dataset\s*(\d)", location or "")))]


# ------------------------------------------------------------------ the four configurations
class Plain:
    """control (no system prompt, nothing but the question) or baseline (sources in the prompt)."""

    def __init__(self, client, baseline: bool):
        from google.genai import types
        self.types, self.client, self.baseline = types, client, baseline
        self.docs = None
        if baseline:
            from src.documents.baseline import baseline_text
            self.docs = baseline_text()

    def ask(self, item, location: str) -> dict:
        t = self.types
        system = None
        if self.baseline:
            sources = [self.docs] + [dataset_text(k) for k in datasets_for(location, item.must_decline)]
            system = BASELINE_RULES + "\n\nSOURCE TEXT\n\n" + "\n\n\n".join(sources)
        cfg = t.GenerateContentConfig(system_instruction=system, temperature=settings.TEMPERATURE,
                                      max_output_tokens=settings.MAX_OUTPUT_TOKENS)
        contents, answers, tin, tout = [], [], 0, 0
        started = time.perf_counter()
        for q in split_followup(item.question):
            contents.append(t.Content(role="user", parts=[t.Part(text=q)]))
            r = generate(self.client, contents, cfg)
            a, b = usage(r)
            tin, tout = tin + a, tout + b
            text = text_of(r) or "(no answer returned)"
            answers.append(text)
            contents.append(t.Content(role="model", parts=[t.Part(text=text)]))
        answer = "\n\n".join(answers) if len(answers) == 1 else \
            "\n\n".join(f"({k}) {a}" for k, a in zip("ab", answers))
        cites = sorted(set(re.findall(r"\[([^\[\]]{3,120})\]", answer))) if self.baseline else []
        return {"answer": answer, "citations": " | ".join(cites), "input_tokens": tin, "output_tokens": tout,
                "latency_s": round(time.perf_counter() - started, 3)}


class Tool:
    """v1 - v4: the full tool (v3 = v2's retrieval settings with v3's one change; v4 = v3 at temperature 1.0)."""

    def __init__(self, client, version: str):
        from src.documents import settings as doc_settings
        from src.documents.retrieve import Retriever
        from src.documents.tool import DocumentTools
        from src.pipeline.run import build, load_prepared
        from src.qa.engine import DataQA
        doc_settings.use_version(version)
        settings.VERSION = version                  # also selects the prompt (src/qa/settings.py PROMPT_VERSIONS)
        try:
            data = load_prepared()
        except FileNotFoundError:
            data = build()
        self.qa = DataQA(data, client, documents=DocumentTools(Retriever.load()))

    def ask(self, item, location: str) -> dict:
        history, answers, records = [], [], []
        for q in split_followup(item.question):
            ans = self.qa.ask(q, history=history)
            history.append(ans)
            records.append(ans.to_record())
            answers.append(ans.answer)
        answer = answers[0] if len(answers) == 1 else "\n\n".join(f"({k}) {a}" for k, a in zip("ab", answers))
        cites = []
        for rec in records:
            for c in rec.get("tool_calls", []):
                res = c.get("result", {})
                for p in res.get("passages", []):
                    if p["citation"] not in cites:
                        cites.append(p["citation"])
                src = res.get("source") or res.get("sources")
                if c.get("name") != "search_documents" and src:
                    label = f"{src} ({c['name']})"
                    if label not in cites:
                        cites.append(label)
        return {"answer": answer, "citations": " | ".join(map(str, cites)),
                "input_tokens": sum(r["tokens"].get("prompt", 0) for r in records),
                "output_tokens": sum(r["tokens"].get("output", 0) + r["tokens"].get("thinking", 0) for r in records),
                "latency_s": round(sum(r["latency_s"] for r in records), 3),
                "status": [r["status"] for r in records], "unsupported_numbers": [r["unsupported_numbers"] for r in records],
                "records": records}


# ------------------------------------------------------------------ failure-analysis format
SCORE_COLUMNS = ["accuracy", "groundedness", "refusal", "completeness", "ambiguous", "notes", "category"]


def analysis_record(rec: dict) -> dict:
    """One record per question as src/evaluation/failures.py reads it (status, tool_calls, retrieval,
    unsupported_numbers, tokens, latency_s); a follow-up pair is merged into one."""
    subs = rec.get("records")
    if not subs:                                   # control / baseline, or a run error
        text = rec["answer"]
        status = "error" if text.startswith("(run error") else \
            "declined" if text.lower().startswith(settings.NOT_AVAILABLE_SENTENCE.lower()) else "answered"
        return {"answer": text, "status": status, "tool_calls": [], "retrieval": [], "unsupported_numbers": [],
                "tokens": {"prompt": rec["input_tokens"] or 0, "output": rec["output_tokens"] or 0},
                "latency_s": rec["latency_s"] or 0}
    statuses = [r["status"] for r in subs]
    status = "error" if "error" in statuses else "declined" if all(x == "declined" for x in statuses) else "answered"
    return {"answer": rec["answer"], "status": status,
            "tool_calls": [c for r in subs for c in r.get("tool_calls", [])],
            "retrieval": [x for r in subs for x in r.get("retrieval", [])],
            "unsupported_numbers": [n for r in subs for n in r.get("unsupported_numbers", [])],
            "tokens": {"prompt": rec["input_tokens"], "output": rec["output_tokens"]},
            "latency_s": rec["latency_s"], "settings": subs[0].get("settings", {})}


def write_analysis_files(name: str, rows: list[dict], items: dict) -> None:
    with open(RESULTS / f"{name}.jsonl", "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps({"run": name, "question": r["question"], "split": r["split"],
                                 "record": analysis_record(r["record"])}, ensure_ascii=False) + "\n")
    with open(RESULTS / f"{name}_scores.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["run", "question", "type", "status", "question text", "ground truth", "answer",
                    "passages shown", "tokens", "latency_s", *SCORE_COLUMNS])
        for r in rows:
            it, a = items[r["question"]], analysis_record(r["record"])
            w.writerow([name, r["question"], it.kind, a["status"], it.question, it.ground_truth, a["answer"],
                        r["record"]["citations"], (a["tokens"]["prompt"] or 0) + (a["tokens"]["output"] or 0),
                        a["latency_s"], *[""] * len(SCORE_COLUMNS)])


# ------------------------------------------------------------------ main
def run(name: str, client, items: dict, locations: dict, only: set[str] | None, out: str | None = None) -> None:
    """Run configuration `name`; the files are written under `out` (default: the configuration's name)."""
    out = out or name
    engine = Plain(client, baseline=(name == "baseline")) if name in ("control", "baseline") else Tool(client, name)
    OUT.mkdir(parents=True, exist_ok=True)
    jl = OUT / f"{out}.jsonl"
    done = {}
    if only and jl.exists():
        done = {r["question"]: r for r in map(json.loads, jl.read_text(encoding="utf-8").splitlines())}
    for qid, item in items.items():
        if only and qid not in only:
            continue
        try:
            rec = engine.ask(item, locations[qid])
        except Exception as exc:          # recorded, not hidden: the row says what went wrong
            rec = {"answer": f"(run error: {exc.__class__.__name__}: {exc})", "citations": "",
                   "input_tokens": "", "output_tokens": "", "latency_s": ""}
        done[qid] = {"run": RUN_LABEL[name] if out == name else out, "question": qid, "split": item.split, "record": rec,
                     "settings": settings.as_dict()}
        print(f"{name} Q{qid}: {rec['latency_s']} s, {rec['input_tokens']} in / {rec['output_tokens']} out")
    order = list(items)
    rows = [done[q] for q in order if q in done]
    jl.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    with open(OUT / f"{out}.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["Run", "QID", "Set", "Question", "Answer (as produced)", "Citation (as produced)",
                    "Input tokens", "Output tokens", "Latency (seconds)"])
        for r in rows:
            it, rec = items[r["question"]], r["record"]
            w.writerow([r["run"], qid_label(r["question"]), SET_LABEL[it.split], it.question, rec["answer"],
                        rec["citations"], rec["input_tokens"], rec["output_tokens"], rec["latency_s"]])
    write_analysis_files(out, rows, items)
    print(f"Wrote {jl}, {OUT / (out + '.csv')}, results/{out}.jsonl and results/{out}_scores.csv")


def selection(items: dict, only: str, split: str) -> set[str] | None:
    """The question ids to run: --only and --split together (None = every question)."""
    chosen = {q.strip() for q in only.split(",") if q.strip()} or None
    unknown = sorted(chosen - set(items)) if chosen else []
    if unknown:
        raise SystemExit(f"--only: not in the question file: {', '.join(unknown)} "
                         f"(use the ids of its question column, for example {next(iter(items), '4')}).")
    if split != "all":
        part = {q for q, it in items.items() if it.split == split}
        outside = [q for q in items if chosen and q in chosen and q not in part]
        if outside:
            raise SystemExit(f"--only: not {split} questions: {', '.join(outside)} (leave them out, or leave out "
                             "--split).")
        chosen = part & chosen if chosen else part
        if not chosen:
            raise SystemExit(f"No {split} questions selected.")
    return chosen


def is_test_set(testset: Path) -> bool:
    return testset.resolve() == TEST_SET.resolve()


def output_name(run_name: str, name: str, testset: Path) -> str | None:
    """The output name, refusing one that could overwrite another run's files (None = the run's own)."""
    if name and run_name == "all":
        raise SystemExit("--name works with one configuration, not with 'all'.")
    if not name:
        if not is_test_set(testset):
            raise SystemExit(f"With another --testset, give --name (for example {run_name}-phrasing) so the "
                             "final runs' files are not overwritten.")
        return None
    if is_test_set(testset):
        raise SystemExit("--name is for another question file (--testset). On the test set a run writes the "
                         "configuration's own files, so each held-out answer is kept in one place.")
    if not (name.startswith(run_name + "-") and NAME.fullmatch(name)):
        raise SystemExit(f"--name must be {run_name}-<label> in lower case letters, digits and hyphens "
                         f"(for example {run_name}-phrasing), so it names this configuration only.")
    if name in RESERVED_NAMES:
        raise SystemExit(f"--name {name} is a scored development run (scripts/run_dev_documents.py).")
    return name


def answered(path: Path, ok_only: bool = False) -> set[str]:
    """The question ids that `path` (results/final/<out>.jsonl) holds an answer for; with ok_only, not
    those whose answer is a run error (run() records the error as the answer)."""
    if not path.exists():
        return set()
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return {r["question"] for r in rows
            if not (ok_only and str(r.get("record", {}).get("answer", "")).startswith("(run error"))}


def held_out_done(path: Path, items: dict, chosen: set[str] | None) -> list[str]:
    """Selected held-out questions whose answers `path` already holds."""
    have = answered(path)
    return [q for q in items if (chosen is None or q in chosen) and q in have and items[q].split == "held-out"]


def check_plan(run_name: str, items: dict, chosen: set[str] | None, out: str | None, testset: Path,
               split: str, rerun_held_out: bool) -> None:
    """Stop before any model call if the run would break the order of the evaluation (brief 7.1, 7.5)."""
    if run_name in ("v3", "v4"):
        from src.qa import prompts
        if prompts.V3_ASPECT is None:
            raise SystemExit(f"{run_name}: v3 has no prompt yet: it is one of the candidate changes in "
                             "src/qa/prompts.py (V3_ASPECTS or V3_OTHER_ASPECTS), chosen at step 3 of "
                             "docs/question_answering.md (\"Everyday wording\"). Set V3_ASPECT to it first.")
    if run_name == "v4" and is_test_set(testset):         # brief 7.5: interventions in sequence
        v3_done = answered(OUT / "v3.jsonl", ok_only=True)
        missing = [q for q, it in items.items() if it.split == "development" and q not in v3_done]
        if missing:
            raise SystemExit(f"v4 is v3 with one more change, so v3 comes first: v3's development question(s) "
                             f"{', '.join(missing)} have no answer yet. Run and score v3 before v4.")
    if run_name in EXTRA_RUNS and is_test_set(testset):
        if chosen is None:
            raise SystemExit(f"{run_name} is run in two steps: --split development first, then, once {run_name} "
                             "is frozen, --split held-out.")
        held = {q for q in chosen if items[q].split == "held-out"}
        if held and held != set(chosen):
            raise SystemExit(f"{run_name}: run the development and the held-out questions in separate steps "
                             "(--split development, then --split held-out).")
        have = answered(OUT / f"{run_name}.jsonl", ok_only=True)
        missing = [q for q, it in items.items() if it.split == "development" and q not in have]
        if held and missing:
            raise SystemExit(f"{run_name}: development question(s) {', '.join(missing)} have no answer yet (or only "
                             f"a run error). Run them with --split development (or --only) first and freeze "
                             f"{run_name} before its held-out questions.")
    if out:
        held = [q for q, it in items.items() if it.split == "held-out" and (chosen is None or q in chosen)]
        if held:
            raise SystemExit(f"A --name run may not hold held-out questions ({', '.join(held[:5])}): they are run "
                             "once, on the test set, into the configuration's own files (brief 7.1).")
        stray = sorted(answered(OUT / f"{out}.jsonl") - set(items))
        if stray:
            raise SystemExit(f"results/final/{out}.jsonl holds answers to questions that are not in this file "
                             f"({', '.join(stray[:5])}); give another --name.")
    for name in (RUNS if run_name == "all" else (run_name,)):
        again = held_out_done(OUT / f"{out or name}.jsonl", items, chosen)
        if again and not rerun_held_out:
            raise SystemExit(f"{name}: held-out question(s) {', '.join(again)} already have an answer in "
                             f"results/final/{out or name}.jsonl. Held-out questions are run once (brief 7.1); "
                             "add --rerun-held-out only if a run error makes it necessary, and record why.")
    if chosen is not None and not out:
        for name in (RUNS if run_name == "all" else (run_name,)):
            if name in RUNS and not (OUT / f"{name}.jsonl").exists():
                raise SystemExit(f"results/final/{name}.jsonl is missing. --only and --split add to the full run's "
                                 "files, so without it the new files would hold only the questions chosen. Put "
                                 "results/final back (it holds the final runs) before re-running questions.")


def documents_missing(run_name: str) -> list[str]:
    """The built document files that the run needs and that are missing: every configuration but the
    control reads them (the baseline the prepared text, the tool the passages)."""
    if all(name == "control" for name in (RUNS if run_name == "all" else (run_name,))):
        return []
    from src.documents import config as doc_config
    from src.documents import passages as doc_passages
    missing = [f"data/documents/text/doc{d.id}.jsonl" for d in doc_config.DOCUMENTS
               if not (doc_config.TEXT_DIR / f"doc{d.id}.jsonl").exists()]
    if not doc_passages.PASSAGES_FILE.exists():
        missing.append("data/documents/passages.jsonl")
    return missing


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("run", choices=RUNS + EXTRA_RUNS + ("all",))
    ap.add_argument("--testset", default=str(TEST_SET))
    ap.add_argument("--only", default="")
    ap.add_argument("--split", choices=SPLITS, default="all")
    ap.add_argument("--name", default="")
    ap.add_argument("--rerun-held-out", action="store_true")
    a = ap.parse_args(argv)
    out = output_name(a.run, a.name, Path(a.testset))
    items = load_items(Path(a.testset))
    only = selection(items, a.only, a.split)
    check_plan(a.run, items, only, out, Path(a.testset), a.split, a.rerun_held_out)
    missing = documents_missing(a.run)
    if missing:
        raise SystemExit(f"{a.run} needs the built documents, and {len(missing)} file(s) are missing (for example "
                         f"{missing[0]}). Build them as in README step 1b, or run on the computer that has them.")
    with open(a.testset, encoding="utf-8-sig") as fh:
        locations = {r["question"].strip(): r.get("source location", "") for r in csv.DictReader(fh)}
    from src.qa.engine import make_client
    client = make_client(api_key())
    for name in (RUNS if a.run == "all" else (a.run,)):
        run(name, client, items, locations, only, out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
