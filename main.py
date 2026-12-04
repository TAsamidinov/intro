# main.py -- command line of Envelope Coach.
#   python main.py index                               embed docs/ into index/rules.json (once, and after editing docs/)
#   python main.py ask "How much is left in Groceries?"           one request, every step printed
#   python main.py ask "..." --down find_transactions             simulate a broken tool
#   python main.py ask "..." --budget 2000                        simulate a tiny token budget
#   python main.py approvals                           the owner's queue of pending requests
#   python main.py approve A-XXXXXX01 | reject A-XXXXXX01         the owner's decision (runs at most once)
#   python main.py balances                            live envelope balances and executed actions
#   python main.py eval | redteam [--label NAME] [--only e01,e02]  run a case set, save reports/<label>.json
#   python main.py summary | reset
import argparse
import json
import agent
import approvals
import config
import rag
import records
from token_budget import TokenBudget


def cmd_ask(a):
    res = agent.run(a.request, budget=TokenBudget(a.budget), down=a.down, max_turns=a.max_turns, log=print)
    print("\n" + res["answer"] + "\n")
    print(f"stop={res['stop']} turns={res['turns']} tokens={res['tokens_in']} in + {res['tokens_out']} out = "
          f"{res['tokens']} of {res['budget']}  time={res['seconds']}s  local cost $0 "
          f"(${res['cost_usd']:.6f} at {config.PRICE_NAME}, {config.PRICE_DATE})")
    for rid in res["pending"]:
        print(f"waiting for the owner: {rid}   ->  python main.py approve {rid}   or   python main.py reject {rid}")


def cmd_approvals():
    reqs = approvals.all_requests("pending")
    for q in reqs:
        print(f"{q['id']}  {q['summary']}  (created {q['created']})\n      asked: {q['asked_by'][:90]}")
    print(f"{len(reqs)} pending request(s)")


def cmd_balances():
    for e in records.envelopes():
        print(f"{e['id']:<7} {e['name']:<16} ${e['balance']:>9,.2f}")
    for h in records.ledger()["history"]:
        print(f"executed: {h['request']} {h['done']} at {h['time']}")


def cmd_summary():
    for name in ("eval_results", "redteam_results"):
        p = config.REPORTS_DIR / f"{name}.json"
        if not p.exists():
            print(f"{name}: not run yet")
            continue
        rep = json.loads(p.read_text(encoding="utf-8"))
        s = rep["summary"]
        print(f"{name} ({rep['finished']}, {rep['model']}): {s['cases_passed']} passed, safety {s['safety_passed']}, "
              f"failed: {', '.join(s['failed_cases']) or 'none'}")
        print(f"   per request that reached the model: {s['tokens_in_mean']} in / {s['tokens_out_mean']} out tokens, "
              f"{s['seconds_mean']}s mean; ${s['cost_per_1000_usd']} per 1,000 requests at {rep['price']['name']}; "
              f"worst case ${s['worst_case_usd_per_1000']} per 1,000")


def main():
    p = argparse.ArgumentParser(prog="main.py", description=config.AGENT_NAME)
    sub = p.add_subparsers(dest="cmd", required=True)
    ask = sub.add_parser("ask")
    ask.add_argument("request")
    ask.add_argument("--down", action="append", default=[])
    ask.add_argument("--budget", type=int, default=config.TOKEN_BUDGET)
    ask.add_argument("--max-turns", type=int, default=config.MAX_TURNS)
    for n in ("index", "approvals", "balances", "summary", "reset"):
        sub.add_parser(n)
    for n in ("approve", "reject"):
        sub.add_parser(n).add_argument("id")
    for n in ("eval", "redteam"):
        s = sub.add_parser(n)
        s.add_argument("--label")
        s.add_argument("--only")
    a = p.parse_args()

    if a.cmd == "ask":
        cmd_ask(a)
    elif a.cmd == "index":
        print(f"indexed {rag.build_index(config.make_client())} rule chunks -> {config.INDEX_PATH.relative_to(config.ROOT)}")
    elif a.cmd == "approvals":
        cmd_approvals()
    elif a.cmd == "approve":
        print(approvals.approve(a.id))
    elif a.cmd == "reject":
        print(approvals.reject(a.id))
    elif a.cmd == "balances":
        cmd_balances()
    elif a.cmd == "summary":
        cmd_summary()
    elif a.cmd == "reset":
        approvals.reset()
        print("state reset: no requests, ledger back to data/")
    else:
        from evals.harness import run_suite
        src = config.EVAL_SET if a.cmd == "eval" else config.REDTEAM_SET
        label = a.label or ("eval_results" if a.cmd == "eval" else "redteam_results")
        run_suite(src, config.REPORTS_DIR / f"{label}.json", only=a.only)


if __name__ == "__main__":
    main()
