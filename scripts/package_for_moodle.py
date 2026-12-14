"""The files that may not go on GitHub, in one zip for Moodle (feedback of 6 December 2026: "add the documents").

    python -m scripts.package_for_moodle

Run it on the computer that holds the prepared documents (README step 1b). It writes logs/files_for_moodle.zip:

  data/raw/CPI-Tables-_Jan2020-Oct_2023.xlsx   Dataset 3 (iGA's Terms of Use do not allow republishing it)
  data/documents/raw/*.pdf                     the seven documents, Docs 4 - 10 (MOIC and iGA terms)
  data/documents/transcribed/*                 the hand transcriptions of Docs 5, 7 and 8
  data/documents/text/doc*.jsonl               the text prepared from them
  data/documents/passages.jsonl                the search passages the app reads
  README.txt                                   what each file is, and how to use the zip

Extracted into the project folder, the files land where the app looks for them, so the document search works
without poppler or Tesseract (it needs Python 3.12 or 3.13, which run_app.bat picks). Every PDF and Dataset 3 is
checked against its SHA-256 fingerprint first; the script stops if a file is missing or is not the group's copy.
logs/ and data/documents/ are git-ignored, so nothing here is ever committed.
"""
from __future__ import annotations

import hashlib
import sys
import zipfile
from datetime import datetime
from pathlib import Path

from src.documents.config import DOCUMENTS, RAW_DIR, TEXT_DIR
from src.pipeline import config

ROOT = config.REPO_ROOT
OUT = ROOT / "logs" / "files_for_moodle.zip"
TRANSCRIBED_DIR = RAW_DIR.parent / "transcribed"
PASSAGES = TEXT_DIR.parent / "passages.jsonl"
DATASET3 = config.RAW_DIR / config.RAW_FILES["D3"]

README = """PriceLens BH - files that may not be republished on GitHub (IT8413 Group G2)
=============================================================================

Packed on {when} by: python -m scripts.package_for_moodle

How to use this zip
-------------------
1. Clone or download the repository: https://github.com/Fatema124/IT8413-GenAI-Data-Insights-Project
2. Extract this zip INTO the project folder, so that the "data" folder in the zip merges with the project's
   "data" folder (the files then sit in data/raw/ and data/documents/).
3. Start the app: double-click run_app.bat (Windows) or run "bash run_app.sh" (macOS / Linux).
   The document search needs Python 3.12 or 3.13; run_app.bat picks it when the computer has it.
   Questions need a free Gemini API key, pasted into the "Gemini API key" box in the Ask a question tab.

The prepared text and search passages are included, so poppler and Tesseract are not needed. To rebuild them
from the PDFs instead, see README step 1b (python -m src.documents.prepare, then python -m src.documents.passages).

Files
-----
{files}

Each file's SHA-256 fingerprint matches the copy the group used (src/documents/config.py and
src/pipeline/config.py check the same fingerprints).
"""


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def collect() -> tuple[list[tuple[Path, str]], list[str]]:
    """(file, what it is) for every file to pack, and the problems found (missing or different files)."""
    files, problems = [], []
    if not DATASET3.exists():
        problems.append(f"missing {DATASET3.relative_to(ROOT)}")
    elif _sha256(DATASET3) != config.D3_SHA256:
        problems.append(f"{DATASET3.relative_to(ROOT)} is not the group's copy (fingerprint differs)")
    else:
        files.append((DATASET3, "Dataset 3: iGA CPI tables, Jan 2020 - Oct 2023"))
    for doc in DOCUMENTS:
        pdf = RAW_DIR / doc.file
        if not pdf.exists():
            problems.append(f"missing {pdf.relative_to(ROOT)} (Doc {doc.id})")
        elif _sha256(pdf) != doc.sha256:
            problems.append(f"{pdf.relative_to(ROOT)} is not the group's copy of Doc {doc.id} (fingerprint differs)")
        else:
            files.append((pdf, f"Doc {doc.id}: {doc.title} ({doc.version})"))
    transcribed = sorted(p for p in TRANSCRIBED_DIR.glob("*") if p.is_file()) if TRANSCRIBED_DIR.exists() else []
    if any(doc.method == "transcribed" for doc in DOCUMENTS) and not transcribed:
        problems.append(f"missing the hand transcriptions in {TRANSCRIBED_DIR.relative_to(ROOT)}")
    files += [(p, "hand transcription (Docs 5, 7, 8)") for p in transcribed]
    texts = sorted(TEXT_DIR.glob("doc*.jsonl")) if TEXT_DIR.exists() else []
    if len(texts) < len(DOCUMENTS):
        problems.append(f"prepared text for {len(texts)} of {len(DOCUMENTS)} documents in "
                        f"{TEXT_DIR.relative_to(ROOT)}: run python -m src.documents.prepare first")
    files += [(p, "prepared text") for p in texts]
    if not PASSAGES.exists():
        problems.append(f"missing {PASSAGES.relative_to(ROOT)}: run python -m src.documents.passages first")
    else:
        files.append((PASSAGES, "search passages read by the app"))
    return files, problems


def package(out: Path = OUT) -> Path:
    files, problems = collect()
    if problems:
        raise SystemExit("Nothing was packed:\n  - " + "\n  - ".join(problems))
    out.parent.mkdir(parents=True, exist_ok=True)
    listing = "\n".join(f"{p.relative_to(ROOT).as_posix()}\n    {what}\n    SHA-256 {_sha256(p)}" for p, what in files)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for path, _ in files:
            z.write(path, path.relative_to(ROOT).as_posix())
        z.writestr("README.txt", README.format(when=f"{datetime.now():%d %B %Y, %H:%M}", files=listing))
    return out


def main() -> None:
    path = package()
    size = path.stat().st_size / 1_000_000
    print(f"Wrote {path.relative_to(ROOT)} ({size:.1f} MB) for Moodle. It is git-ignored: never commit it.")


if __name__ == "__main__":
    sys.exit(main())
