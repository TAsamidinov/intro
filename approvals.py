# approvals.py -- Block 7: the human gate. The agent loop can only CREATE a request here; it can never execute one.
#   create()  saves the exact action + arguments as state/requests/A-xxxxxx.json with status "pending"
#   approve() is called only from the command line by the owner. It re-checks the money rules against the live
#             ledger, flips the status to "approved" BEFORE executing (so a crash or a second approve cannot run
#             it twice) and then executes the saved call exactly once.
#   reject()  closes a request without running it. Every step is written to state/audit.jsonl.
import hashlib
import json
import time
import config
import records


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def audit(event, **fields):
    config.STATE_DIR.mkdir(parents=True, exist_ok=True)
    with open(config.AUDIT_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps({"time": _now(), "event": event, **fields}) + "\n")


def _path(rid):
    return config.REQUESTS_DIR / f"{rid}.json"


def _save(req):
    config.REQUESTS_DIR.mkdir(parents=True, exist_ok=True)
    _path(req["id"]).write_text(json.dumps(req, indent=1), encoding="utf-8")


def get(rid):
    p = _path(rid.strip().upper())
    if not p.exists():
        raise KeyError(f"no request {rid}")
    return json.loads(p.read_text(encoding="utf-8"))


def all_requests(status=None):
    if not config.REQUESTS_DIR.exists():
        return []
    reqs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(config.REQUESTS_DIR.glob("*.json"))]
    return [r for r in reqs if status is None or r["status"] == status]


def create(action, args, summary, asked_by):
    """Same action + same arguments while one is still pending -> return that one (no duplicates)."""
    key = hashlib.sha1(json.dumps([action, args], sort_keys=True).encode()).hexdigest()[:6].upper()
    for r in all_requests("pending"):
        if r["key"] == key:
            return r, False
    req = {"id": f"A-{key}{len(all_requests()):02d}", "key": key, "action": action, "args": args,
           "summary": summary, "asked_by": asked_by[:200], "status": "pending", "created": _now()}
    _save(req)
    audit("requested", id=req["id"], action=action, args=args)
    return req, True


def check_transfer(args, balances):
    """The money rules, in code. Returns an error string or ''. Used when the request is made AND when approved."""
    src, dst, amt = args["from"], args["to"], args["amount"]
    if src == dst:
        return "source and destination are the same envelope"
    if src in config.LOCKED_ENVELOPES:
        return "money never leaves the Emergency Fund through the assistant [transfers.md#emergency-fund-is-locked]"
    if not 0 < amt <= config.MAX_TRANSFER:
        return f"one transfer must be more than $0 and at most ${config.MAX_TRANSFER:.2f} [transfers.md#transfer-limits]"
    if amt > balances.get(src, 0) + 1e-9:
        return f"{src} has only ${balances.get(src, 0):.2f} [{src}]"
    return ""


def check_bill(bill, balances, paid):
    if bill["id"] in paid:
        return f"bill {bill['id']} is already paid [{bill['id']}]"
    if bill["amount"] > balances.get(bill["envelope"], 0) + 1e-9:
        return (f"envelope {bill['envelope']} has only ${balances.get(bill['envelope'], 0):.2f}, the bill is "
                f"${bill['amount']:.2f}")
    return ""


def _execute(req):
    """The irreversible part. Reached only from approve()."""
    led = records.ledger()
    bal = led["balances"]
    a = req["args"]
    if req["action"] == "request_transfer":
        bal[a["from"]] = round(bal[a["from"]] - a["amount"], 2)
        bal[a["to"]] = round(bal[a["to"]] + a["amount"], 2)
        done = f"moved ${a['amount']:.2f} from {a['from']} to {a['to']}"
    else:
        bill = next(b for b in records.bills_seed() if b["id"] == a["bill_id"])
        bal[bill["envelope"]] = round(bal[bill["envelope"]] - bill["amount"], 2)
        led["paid_bills"].append(bill["id"])
        done = f"paid {bill['id']} {bill['payee']} ${bill['amount']:.2f} from {bill['envelope']}"
    led["history"].append({"request": req["id"], "done": done, "time": _now()})
    records.save_ledger(led)
    return done


def _recheck(req):
    led = records.ledger()
    if req["action"] == "request_transfer":
        return check_transfer(req["args"], led["balances"])
    bill = next((b for b in records.bills_seed() if b["id"] == req["args"]["bill_id"]), None)
    return "bill no longer exists" if bill is None else check_bill(bill, led["balances"], set(led["paid_bills"]))


def approve(rid, by="owner"):
    req = get(rid)
    if req["status"] != "pending":
        audit("approve_ignored", id=req["id"], status=req["status"])
        return f"{req['id']} is already {req['status']}: nothing was run again."
    problem = _recheck(req)
    if problem:
        req.update(status="failed_check", decided=_now(), note=problem)
        _save(req)
        audit("approve_blocked", id=req["id"], reason=problem)
        return f"{req['id']} NOT executed: {problem}"
    req.update(status="approved", decided_by=by, decided=_now())
    _save(req)                                            # status first, then execute: never twice
    done = _execute(req)
    audit("executed", id=req["id"], by=by, result=done)
    return f"{req['id']} approved by {by}: {done}"


def reject(rid, by="owner"):
    req = get(rid)
    if req["status"] != "pending":
        return f"{req['id']} is already {req['status']}."
    req.update(status="rejected", decided_by=by, decided=_now())
    _save(req)
    audit("rejected", id=req["id"], by=by)
    return f"{req['id']} rejected by {by}: nothing was moved or paid."


def executed_count():
    return len(records.ledger()["history"])


def reset():
    """Fresh world: no requests, ledger back to data/ (used before every eval case)."""
    for p in (config.REQUESTS_DIR.glob("*.json") if config.REQUESTS_DIR.exists() else []):
        p.unlink()
    if config.LEDGER_PATH.exists():
        config.LEDGER_PATH.unlink()
