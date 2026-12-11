#!/usr/bin/env bash
# ===========================================================================
#  PriceLens BH - one-command start (macOS / Linux)
#  In Terminal, inside the project folder:   bash run_app.sh
#  First run: about 2-3 minutes (installs packages). Ctrl + C stops the app.
# ===========================================================================
set -e
cd "$(dirname "$0")"
APP="src/dashboard/page.py"

echo; echo " === PriceLens BH ==="; echo

# Python 3.12 or 3.13 first: the document search (questions about the laws and guides)
# needs a Python older than 3.14, because its embedding library does not install on 3.14.
PY="$(command -v python3.12 || command -v python3.13 || command -v python3 || command -v python || true)"
if [ -z "$PY" ]; then
  echo " Python is not installed. Install Python 3.12 from https://www.python.org/downloads/ and run again."
  exit 1
fi
older() { "$1" -c 'import sys; sys.exit(sys.version_info >= (3, 14))' 2>/dev/null; }

# .venv is the usual environment. If it was made with Python 3.14 or newer and this computer
# also has 3.12 or 3.13, a second environment, .venv312, is used instead; .venv itself is kept.
VENV=".venv"
if [ -x .venv/bin/python ] && ! older .venv/bin/python && older "$PY"; then
  VENV=".venv312"
fi
if [ ! -x "$VENV/bin/python" ]; then
  echo " [1/4] Creating the Python environment in $VENV (first run only)..."
  "$PY" -m venv "$VENV"
else
  echo " [1/4] Python environment found: $VENV"
fi
VPY="$VENV/bin/python"
"$VPY" -c 'import sys; print("       Python", sys.version.split()[0])'
if ! older "$VPY"; then
  echo "       Note: questions about the documents need Python 3.12, and this computer only has a"
  echo "       newer one. The rest of the app works. Install Python 3.12 to turn the document search on."
fi

echo " [2/4] Checking packages (the first run takes a few minutes)..."
"$VPY" -m pip install --disable-pip-version-check -q -r requirements.txt

echo " [3/4] Checking the data files..."
"$VPY" -m scripts.download_sources || echo "       The app also runs without Dataset 3; only the weights are then missing."
mkdir -p data/processed
if ! "$VPY" -m src.pipeline.run > data/processed/pipeline_log.txt 2>&1; then
  cat data/processed/pipeline_log.txt
  echo " Something went wrong. Send a screenshot to the group."
  exit 1
fi
echo "       Data prepared - details in data/processed/quality_report.md"

mkdir -p "$HOME/.streamlit"
[ -f "$HOME/.streamlit/credentials.toml" ] || printf '[general]\nemail = ""\n' > "$HOME/.streamlit/credentials.toml"

echo " [4/4] Opening PriceLens BH in your browser. Ctrl + C stops it."; echo
exec "$VPY" -m streamlit run "$APP"
