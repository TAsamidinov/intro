# evals/measure_overhead.py -- how many input tokens are FIXED overhead re-sent on every model call?
# Three real calls (max_tokens=1): request only, + SOUL.md, + SOUL.md and the 6 tool specs. Saves
# reports/prompt_overhead.json.   Run:  python evals/measure_overhead.py
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config, context, tools  # noqa: E402

REQUEST = "How much is left in my Groceries envelope?"


def prompt_tokens(llm, messages, specs=None):
    resp = llm.chat.completions.create(model=config.CHAT_MODEL, messages=messages, max_tokens=1, temperature=0,
                                       **({"tools": specs} if specs else {}))
    return resp.usage.prompt_tokens


def main():
    llm = config.make_client()
    bare = prompt_tokens(llm, [{"role": "user", "content": REQUEST}])
    soul = prompt_tokens(llm, context.start_messages(REQUEST))
    full = prompt_tokens(llm, context.start_messages(REQUEST), tools.SPECS)
    out = {"request": REQUEST, "request_only": bare, "with_soul": soul, "with_soul_and_tools": full,
           "soul_tokens": soul - bare, "tool_spec_tokens": full - soul, "fixed_overhead_per_call": full - bare}
    path = config.REPORTS_DIR / "prompt_overhead.json"
    path.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))
    print(f"saved {path.relative_to(config.ROOT)}")


if __name__ == "__main__":
    main()
