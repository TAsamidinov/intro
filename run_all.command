#!/bin/bash
# run_all.command -- double-click in Finder (or run ./run_all.command): installs, indexes and runs every saved eval.
cd "$(dirname "$0")" || exit 1
set -e
export PYTHONUNBUFFERED=1
python3 -m venv .venv
source .venv/bin/activate
pip install -q -r requirements.txt
ollama pull qwen2.5:3b
ollama pull nomic-embed-text
python main.py index
python -m pytest -q > reports/pytest_output.txt || true
tail -1 reports/pytest_output.txt
python main.py eval 2>&1 | tee reports/eval_console.txt
python main.py redteam 2>&1 | tee reports/redteam_console.txt
python evals/measure_overhead.py
python main.py summary
echo; echo "ALL DONE - you can close this window."
