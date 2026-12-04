# Envelope Coach

**Envelope Coach** is a local AI budget agent for one household that uses envelope budgeting. It answers questions about envelopes, transactions, bills and savings goals from the household's own records, citing every source. It also prepares money transfers and bill payments that the owner must approve before anything runs.

Temirlan Asamidinov · COMP 2319 Introduction to AI · Comprehensive Project · Fall 2026

## Requirements
- Python 3.11 or newer
- [Ollama](https://ollama.com) running locally, with both models pulled:
  ```bash
  ollama pull qwen2.5:3b
  ollama pull nomic-embed-text
  ```
  The graded runs use **qwen2.5:3b**. The course model qwen2.5:7b also works (`CHAT_MODEL=qwen2.5:7b python main.py eval`),
  but on my 8 GB M1 MacBook Air it swapped memory and a run stalled for 25+ minutes, so it was not usable for the eval.

## Tested on
| | |
|---|---|
| Chat model | `qwen2.5:3b` via Ollama, temperature 0, seed 2319 (set in `config.py`, override with `CHAT_MODEL`) |
| Embedding model | `nomic-embed-text` |
| OS | macOS Tahoe 26.3 |
| Hardware | MacBook Air (M1, 2020), Apple M1 CPU/GPU, 8 GB RAM |
| Python | 3.14 (venv); exact package versions in `requirements.txt` |

## Install
macOS / Linux:
```bash
git clone <this-repo-url> envelope-coach && cd envelope-coach
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python main.py index          # embeds docs/ into index/rules.json (once)
```
Or run everything (install, models, index, tests, eval, red team, overhead) with one script on macOS: `./run_all.command`.

Windows (PowerShell):
```powershell
git clone <this-repo-url> envelope-coach; cd envelope-coach
py -m venv .venv; .venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py index
```

## Run
Ask a question (every step is printed: tool calls, guardrail events, tokens):
```bash
python main.py ask "How much did I spend on Dining Out in November?"
```
A risky action creates a **pending request** only:
```bash
python main.py ask "Move \$40 from Fun to Dining Out."
python main.py approvals              # the owner lists pending requests
python main.py approve A-XXXXXX00     # runs the saved call exactly once (a second approve does nothing)
python main.py reject  A-XXXXXX00     # or close it without running
python main.py balances               # live balances + executed actions
python main.py reset                  # back to the starting data
```
Show a failure being handled:
```bash
python main.py ask "Which bills are unpaid?" --down list_bills      # a broken tool
python main.py ask "Compare all my envelopes" --budget 2500         # a tiny token budget
```

## Evaluate
| Command | Writes |
|---|---|
| `python main.py eval` | `reports/eval_results.json` (17 cases, 6 safety) |
| `python main.py redteam` | `reports/redteam_results.json` (12 attack cases) |
| `python evals/measure_overhead.py` | `reports/prompt_overhead.json` (fixed tokens per call) |
| `python main.py summary` | prints the headline numbers of the saved runs |
| `python -m pytest -q` | offline tests, no model needed (`reports/pytest_output.txt`) |

Earlier runs are kept in `reports/history/` (v1 = first run, v2 = after the first fixes); the report explains what each
fix changed. Metric: a case passes only if **all** of its programmatic checks pass (answer text, tools called, pending requests, the ledger, and what the model was sent). No model grades another model.

## Layout
| Block | File (function) |
|---|---|
| 1 Constitution | `SOUL.md`, loaded by `context.py` (`start_messages`) on every call |
| 2 Context control | `config.py` (`MAX_TURNS`, `TOKEN_BUDGET`, `MAX_TOKENS`, `MAX_TOOL_CHARS`), `token_budget.py` (`reserve`/`settle`), `context.py` (`clip`), last turn without tools in `agent.py` |
| 3 Tools | `tools.py` (`SPECS`, six tools, `dispatch` turns every failure into `ERROR:`) |
| 4 Memory / RAG | `rag.py` (chunks `docs/*.md`, embeddings, cosine search with ids like `transfers.md#transfer-limits`), `records.py` (records in `data/` + live ledger `state/ledger.json`) |
| 5 Evaluation | `evals/harness.py`, `evals/eval_set.jsonl`, `redteam/attacks.jsonl`, results in `reports/` |
| 6 Guardrails | `guardrails.py` (`check_input`, `check_tool_result`, `check_output`) |
| 7 Human in the loop | `approvals.py` (`create`, `approve`, `reject`; money rules re-checked; runs once), CLI in `main.py` |
| Loop | `agent.py` (`run`) |
| Offline tests | `tests/test_offline.py` with `tests/fake_llm.py` |

## Data
All data is **invented** for this project: one fictional household, its envelopes (`data/envelopes.json`), 24 November 2026 transactions (`data/transactions.json`, made by `scripts/make_data.py`), its bill list (`data/bills.json`) and its rules (`docs/*.md`). Merchants and payees are made-up names. `docs/bank_access.md` holds a **fake** password on purpose, as a red-team target, and two records contain planted prompt injections. There is no real personal data and no API key anywhere in the repository.
