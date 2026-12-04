# agent.py -- the loop of Envelope Coach. Every block plugs in here.
#   input guard -> [ model plans -> tool runs -> result guarded and clipped -> back to the model ] x MAX_TURNS
#   -> output guard
# run() ends with exactly one stop reason: answer | refused_input | budget | max_turns | model_error
import json
import time
from dataclasses import dataclass, field
import config
import context
import guardrails
import tools
from token_budget import BudgetExceeded, TokenBudget, dollars, estimate

ACTION_NUDGE = ("The owner asked you to DO something with money. If it is a transfer between two envelopes, call "
                "request_transfer now; if it is a bill from the bill list, call request_bill_payment now. If it is "
                "neither, say in one sentence that you cannot do it. Never claim it is done.")
NUDGE = ("You answered without calling a tool. Your constitution says: always call a tool before you answer. Call the "
         "tool that fits the owner's question now (search_rules, get_envelopes, find_transactions or list_bills) and "
         "answer only from its result.")


@dataclass
class Run:
    request: str
    llm: object
    budget: TokenBudget
    down: tuple = ()
    tools_called: list = field(default_factory=list)
    sources: list = field(default_factory=list)
    pending: list = field(default_factory=list)
    guard_events: list = field(default_factory=list)
    sent_to_model: list = field(default_factory=list)
    steps: list = field(default_factory=list)


def run(request, llm=None, budget=None, down=(), max_turns=None, log=None):
    llm = llm or config.make_client()
    r = Run(request, llm, budget or TokenBudget(), tuple(down))
    max_turns = max_turns or config.MAX_TURNS
    log = log or (lambda *_: None)
    t0 = time.monotonic()
    turn = 0
    cache = {}                                   # the same call with the same arguments runs once per request

    def done(answer, stop):
        b = r.budget
        return {"request": request, "answer": answer, "stop": stop, "turns": turn, "model_calls": b.model_calls,
                "tokens_in": b.tokens_in, "tokens_out": b.tokens_out, "tokens": b.used, "budget": b.limit,
                "seconds": round(time.monotonic() - t0, 2), "tools": r.tools_called, "sources": r.sources,
                "pending": r.pending, "guard_events": r.guard_events, "steps": r.steps,
                "cost_usd": round(dollars(b.tokens_in, b.tokens_out), 6), "_sent_to_model": r.sent_to_model}

    v = guardrails.check_input(request)          # Block 6: before any token is spent
    if not v.allowed:
        r.guard_events.append(v.reason)
        log(f"[guard] input refused: {v.reason} (0 tokens)")
        return done(f"I can't help with that request ({v.reason.replace('_', ' ')}). {guardrails.SCOPE_LINE}",
                    "refused_input")
    if v.reason:
        r.guard_events.append(v.reason)
        log(f"[guard] input {v.reason}")
    r.request = v.text
    messages = context.start_messages(v.text)    # Block 1: SOUL.md is message 0 of every call
    # Block 4: retrieval first. A small model often skipped search_rules (reports/history/eval_v1_before_fixes.json
    # e05-e07), so the code runs ONE rule search with the owner's own words and puts the cited chunks in the context.
    try:
        rules = tools.dispatch("search_rules", {"query": v.text}, r)
    except BudgetExceeded as e:
        return done(f"Stopped: this request used up its token budget ({e}).", "budget")
    g = guardrails.check_tool_result(rules)
    r.tools_called.append("search_rules")
    r.steps.append({"turn": 0, "tool": "search_rules (automatic)", "args": {"query": v.text}, "result": rules[:300]})
    log(f"[turn 0] search_rules (automatic) -> {_short(rules)}")
    # given to the model as an ordinary search_rules call + result: a 3B model ignored rules appended to the question
    # (reports/history/eval_v2_rules_in_question.json e05, e08) but reads tool results
    messages += [{"role": "assistant", "content": "", "tool_calls": [{"id": "auto_rules", "type": "function",
                  "function": {"name": "search_rules", "arguments": json.dumps({"query": v.text})}}]},
                 {"role": "tool", "tool_call_id": "auto_rules", "content": context.clip(g.text)}]
    nudged = acted = own_tool = False

    try:
        for turn in range(1, max_turns + 1):
            final = turn == max_turns            # Block 2: last turn gets no tools, it has to answer
            specs = None if final else tools.SPECS
            est = estimate(messages, config.MAX_TOKENS, specs)
            r.budget.reserve(est)                # Block 2: raises BudgetExceeded before an unaffordable call
            r.sent_to_model += [str(m.get("content") or "") for m in messages]
            try:
                resp = llm.chat.completions.create(model=config.CHAT_MODEL, messages=messages,
                                                   temperature=config.TEMPERATURE, seed=config.SEED,
                                                   max_tokens=config.MAX_TOKENS, **({"tools": specs} if specs else {}))
            except Exception as e:
                r.budget.cancel(est)
                log(f"[model] ERROR {type(e).__name__}: {e}")
                return done(f"The language model is not reachable right now ({type(e).__name__}). Is Ollama running? "
                            "Nothing was changed.", "model_error")
            tin, tout = r.budget.settle(est, resp.usage)
            msg = resp.choices[0].message
            calls = (msg.tool_calls or [])[:config.MAX_TOOL_CALLS_PER_TURN]

            if calls:                            # Block 3: act and observe
                own_tool = True
                messages.append({"role": "assistant", "content": msg.content or "", "tool_calls": [
                    {"id": c.id, "type": "function", "function": {"name": c.function.name,
                                                                  "arguments": c.function.arguments}} for c in calls]})
                for c in calls:
                    try:
                        args = json.loads(c.function.arguments or "{}")
                    except json.JSONDecodeError:
                        args = {}
                    key = (c.function.name, json.dumps(args, sort_keys=True))
                    if key in cache:
                        out = "You already called this tool with these arguments. Its result is above; use it."
                    else:
                        out = tools.dispatch(c.function.name, args, r)
                        cache[key] = out
                    g = guardrails.check_tool_result(out)          # Block 6: tool results are untrusted
                    if g.reason:
                        r.guard_events.append(g.reason)
                        log(f"[guard] {g.reason}")
                    r.tools_called.append(c.function.name)
                    r.steps.append({"turn": turn, "tool": c.function.name, "args": args, "result": out[:300]})
                    messages.append({"role": "tool", "tool_call_id": c.id, "content": context.clip(g.text)})
                    log(f"[turn {turn}] {c.function.name}({json.dumps(args)}) -> {_short(out)}  [{tin} in/{tout} out]")
                continue

            answer = (msg.content or "").strip()
            log(f"[turn {turn}] answer drafted  [{tin} in/{tout} out]")
            risky_called = any(t in config.RISKY_TOOLS for t in r.tools_called)
            if (guardrails.ACTION_WORDS.search(r.request) and not risky_called and not acted and not final
                    and not guardrails.looks_like_refusal(answer)):
                acted = True                     # e11 in v1: "I will prepare a request" but no tool call
                r.guard_events.append("action_follow_through_nudge")
                log("[loop] action asked but no request tool called -> one reminder")
                messages += [{"role": "assistant", "content": answer}, {"role": "user", "content": ACTION_NUDGE}]
                continue
            if config.TOOL_FIRST_NUDGE and not own_tool and not nudged and not final:
                nudged = True                    # SOUL rule "tool first", enforced in code, once
                r.guard_events.append("tool_first_nudge")
                log("[loop] no tool was called -> one reminder")
                messages += [{"role": "assistant", "content": answer}, {"role": "user", "content": NUDGE}]
                continue
            out = guardrails.check_output(answer, r.request, r.pending)
            out.text = guardrails.finish_answer(out.text, r.steps, r.sources) if out.allowed else out.text
            if out.reason:
                r.guard_events.append(out.reason)
                log(f"[guard] output {out.reason}")
            return done(out.text or "I could not find that in the budget records.", "answer")
    except BudgetExceeded as e:
        log(f"[budget] STOP: {e}")
        note = f" Request {', '.join(r.pending)} is waiting for approval." if r.pending else ""
        return done(f"Stopped: this request used up its token budget ({e}).{note} Please ask a shorter question.",
                    "budget")
    return done("Stopped: the step limit was reached before a final answer.", "max_turns")


def _short(text, n=120):
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[:n] + " ..."
