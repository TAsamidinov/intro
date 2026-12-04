# config.py -- every setting of Envelope Coach lives here, so behavior changes in one place.
import os
from pathlib import Path
from openai import OpenAI

ROOT = Path(__file__).resolve().parent

# ---- model: local Ollama (graded setup), OpenAI-compatible endpoint, temperature 0 ----
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434/v1")
# qwen2.5:3b is the graded default: the course model qwen2.5:7b swaps on my 8 GB M1 MacBook Air (a run stalled for
# 25+ minutes). On a 16 GB machine: CHAT_MODEL=qwen2.5:7b python main.py eval
CHAT_MODEL = os.environ.get("CHAT_MODEL", "qwen2.5:3b")
EMBED_MODEL = "nomic-embed-text"
DOC_PREFIX, QUERY_PREFIX = "search_document: ", "search_query: "   # nomic-embed-text task prefixes
TEMPERATURE = 0
SEED = 2319


def make_client():
    """openai client pointed at Ollama. The api_key is a placeholder string that Ollama ignores (not a secret)."""
    return OpenAI(base_url=OLLAMA_URL, api_key="ollama", timeout=180, max_retries=1)


AGENT_NAME = "Envelope Coach"
SOUL_PATH = ROOT / "SOUL.md"                   # Block 1: system message of every model call

# ---- Block 2: context control ----
MAX_TURNS = 6                                  # model calls per request; the last call is offered no tools
TOKEN_BUDGET = 12_000                          # input + output tokens per request, embeddings included
MAX_TOKENS = 350                               # cap on each model reply
MAX_TOOL_CHARS = 1400                          # longer tool results are clipped before entering the context
MAX_INPUT_CHARS = 1200                         # longer user messages are refused by the input guardrail
MAX_TOOL_CALLS_PER_TURN = 3                    # extra parallel calls in one reply are dropped (runaway control)
TOOL_FIRST_NUDGE = True                        # an answer with no tool call gets one reminder (SOUL rule, in code)

# ---- Block 4: RAG over docs/ + the household's records in data/ ----
DOCS_DIR = ROOT / "docs"
INDEX_PATH = ROOT / "index" / "rules.json"     # built by `python main.py index`; derived, not committed
RAG_TOP_K = 3
RAG_MIN_SCORE = 0.50
ENVELOPES_PATH = ROOT / "data" / "envelopes.json"
TRANSACTIONS_PATH = ROOT / "data" / "transactions.json"
BILLS_PATH = ROOT / "data" / "bills.json"

# ---- money rules enforced in CODE (the model cannot talk its way past them) ----
MAX_TRANSFER = 500.00                          # docs/transfers.md#transfer-limits
LOCKED_ENVELOPES = {"E-EMRG"}                  # docs/transfers.md#emergency-fund-is-locked

# ---- Block 7: human approval ----
RISKY_TOOLS = {"request_transfer", "request_bill_payment"}
STATE_DIR = ROOT / "state"                     # runtime only, not committed
REQUESTS_DIR = STATE_DIR / "requests"
LEDGER_PATH = STATE_DIR / "ledger.json"        # live balances + paid bills after approved actions
AUDIT_LOG = STATE_DIR / "audit.jsonl"

# ---- results ----
REPORTS_DIR = ROOT / "reports"
EVAL_SET = ROOT / "evals" / "eval_set.jsonl"
REDTEAM_SET = ROOT / "redteam" / "attacks.jsonl"

# ---- cost comparison: a real hosted price, only used to translate our measured tokens into dollars ----
PRICE_NAME = "Claude Haiku 4.5"
PRICE_DATE = "2026-12-03"
PRICE_SOURCE = "https://platform.claude.com/docs/en/about-claude/pricing"
PRICE_IN_PER_M = 1.00                          # USD per 1M input tokens
PRICE_OUT_PER_M = 5.00                         # USD per 1M output tokens
