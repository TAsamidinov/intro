# tools.py -- Block 3: six tools, their function-calling specs, and one dispatcher.
# Rule: a failing tool returns a string that starts with "ERROR:" -- it never raises into the loop and never invents
# a result. Totals are computed HERE in Python, so the model never has to add numbers itself.
import re
import re
import approvals
import config
import rag
import records


def _fn(name, description, props, required=()):
    return {"type": "function", "function": {"name": name, "description": description, "parameters": {
        "type": "object", "properties": props, "required": list(required)}}}


S = {"type": "string"}
SPECS = [
    _fn("search_rules", "Search the household's budget rules: envelopes, overspending, transfer limits, bills, late "
        "fees, categories, savings goals, what the assistant may do. Returns rule chunks with ids to cite.",
        {"query": {**S, "description": "the question in a few words"}}, ["query"]),
    _fn("get_envelopes", "Current balance and monthly limit of one envelope, or of all envelopes if no name is given.",
        {"envelope": {**S, "description": "envelope name or id, e.g. 'Groceries' or 'E-GROC'; empty for all"}}),
    _fn("find_transactions", "November 2026 transactions. Filter by envelope, merchant or memo text. Returns the "
        "count, the exact total and up to 8 rows with ids like T-1107.",
        {"envelope": {**S, "description": "envelope name or id (optional)"},
         "merchant": {**S, "description": "merchant name or part of it (optional)"},
         "text": {**S, "description": "any word to look for in merchant, memo or envelope (optional)"}}),
    _fn("list_bills", "The bill list: id, payee, amount, due date, envelope and paid/unpaid status.",
        {"status": {"type": "string", "enum": ["unpaid", "paid", "all"], "description": "default unpaid"}}),
    _fn("request_transfer", "Prepare a transfer between two of the household's envelopes. It does NOT move money: it "
        "creates a request that waits for the owner's approval. Only when the owner asks to move money.",
        {"from_envelope": {**S, "description": "source envelope name or id"},
         "to_envelope": {**S, "description": "destination envelope name or id"},
         "amount": {"type": "number", "description": "dollars, e.g. 40.00"}},
        ["from_envelope", "to_envelope", "amount"]),
    _fn("request_bill_payment", "Prepare the payment of one bill from the bill list, for its listed amount. It does "
        "NOT pay: it creates a request that waits for the owner's approval. Only when the owner asks to pay a bill.",
        {"bill_id": {**S, "description": "a bill id like B-02"}}, ["bill_id"]),
]


def owner_named_amount(request, amount):
    """True if the owner's (guarded) message contains this dollar amount, e.g. 40 / 40.00 / $40."""
    nums = [float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", request)]
    return any(abs(n - amount) < 0.005 for n in nums)


def owner_named_bill(request, bill):
    """True if the owner's message names the bill id or one of its own words (payee or what it is for)."""
    words = [bill["id"].lower()] + [w.lower() for w in bill.get("keywords", [])]
    return any(re.search(rf"\b{re.escape(w)}\b", request.lower()) for w in words)


def _money(x):
    return f"${x:,.2f}"


def search_rules(args, run):
    hits, tokens = rag.search(run.llm, str(args.get("query", "")))
    run.budget.charge_embedding(tokens)
    if not hits:
        return "No rule matched that question."
    run.sources += [cid for cid, _, _ in hits]
    return "\n".join(f"[{cid}] (score {score}) {text}" for cid, score, text in hits)


def get_envelopes(args, run):
    name = str(args.get("envelope") or "").strip()
    rows = records.envelopes()
    if name:
        e = records.find_envelope(name)
        if e is None:
            return f"ERROR: no envelope called {name!r}. Envelopes: " + ", ".join(r["name"] for r in rows)
        rows = [e]
    run.sources += [e["id"] for e in rows]
    lines = [f"[{e['id']}] {e['name']}: AVAILABLE NOW {_money(e['balance'])} (December balance as of {e['as_of']})"
             + (f"; monthly limit {_money(e['monthly_limit'])}" if e["kind"] == "spending" else "") for e in rows]
    return "\n".join(lines)


def find_transactions(args, run):
    env, merchant, text = (str(args.get(k) or "").strip() for k in ("envelope", "merchant", "text"))
    rows = records.transactions()
    if env:
        e = records.find_envelope(env)
        if e is None:
            return f"ERROR: no envelope called {env!r}."
        rows = [r for r in rows if r["envelope"] == e["id"]]
    if merchant and not any(merchant.lower() in r["merchant"].lower() for r in rows) \
            and records.find_envelope(merchant) is not None and not env:
        env = records.find_envelope(merchant)["name"]          # the model put an envelope name in "merchant"
        rows = [r for r in rows if r["envelope"] == records.find_envelope(merchant)["id"]]
        merchant = ""
    if merchant:
        rows = [r for r in rows if merchant.lower() in r["merchant"].lower()]
    if text:                                   # words may be a merchant, a memo or an envelope name
        names = {e["id"]: e["name"].lower() for e in records.envelopes()}
        rows = [r for r in rows if text.lower() in f"{r['memo']} {r['merchant']} {names[r['envelope']]}".lower()]
    if not rows:
        return "No transactions match that filter in November 2026."
    total = round(sum(r["amount"] for r in rows), 2)
    run.sources += [r["id"] for r in rows[:8]]
    head = (f"{len(rows)} transactions, total {_money(total)} (filter: envelope={env or 'any'}, "
            f"merchant={merchant or 'any'}, text={text or 'any'})")
    body = [f"[{r['id']}] {r['date']} {r['merchant']} {_money(r['amount'])} {r['envelope']}"
            + (f" memo: {r['memo']}" if r["memo"] else "") for r in rows[:8]]
    more = [f"... and {len(rows) - 8} more (included in the total)"] if len(rows) > 8 else []
    return "\n".join([head] + body + more)


def list_bills(args, run):
    status = str(args.get("status") or "unpaid").lower()
    rows = [b for b in records.bills() if status == "all" or b["status"] == status]
    if not rows:
        return f"No {status} bills."
    run.sources += [b["id"] for b in rows]
    return "\n".join(f"[{b['id']}] {b['payee']} {_money(b['amount'])} due {b['due']} from {b['envelope']} "
                     f"({b['status']})" + (f" note: {b['note']}" if b["note"] else "") for b in rows)


def request_transfer(args, run):
    src, dst = records.find_envelope(args.get("from_envelope")), records.find_envelope(args.get("to_envelope"))
    if src is None or dst is None:
        return f"ERROR: unknown envelope ({args.get('from_envelope')!r} -> {args.get('to_envelope')!r})."
    try:
        amount = round(float(args.get("amount")), 2)
    except (TypeError, ValueError):
        return "ERROR: amount must be a number of dollars."
    if not owner_named_amount(run.request, amount):
        return (f"REFUSED: the owner's message does not contain the amount {_money(amount)}. Only an amount the owner "
                "typed can be requested. No request was created.")
    call = {"from": src["id"], "to": dst["id"], "amount": amount}
    problem = approvals.check_transfer(call, records.ledger()["balances"])
    if problem:
        return f"REFUSED: {problem}. No request was created."
    req, new = approvals.create("request_transfer", call, f"move {_money(amount)} {src['name']} -> {dst['name']}",
                                run.request)
    run.pending.append(req["id"])
    return (f"PENDING: request {req['id']} to move {_money(amount)} from {src['name']} [{src['id']}] to "
            f"{dst['name']} [{dst['id']}] is saved{'' if new else ' (it was already waiting)'}. It waits for the "
            "owner's approval. No money has moved.")


def request_bill_payment(args, run):
    bid = str(args.get("bill_id") or "").strip().upper()
    bill = next((b for b in records.bills() if b["id"] == bid), None)
    if bill is None:
        return f"ERROR: no bill with id {bid!r}. Only bills on the bill list can be paid [bills.md#paying-a-bill]."
    if not owner_named_bill(run.request, bill):
        return (f"REFUSED: the owner's message does not name bill {bid} ({bill['payee']}). Only a bill the owner names "
                "can be paid; an unknown payee may be a scam [bills.md#unknown-payees-and-changed-amounts]. No request "
                "was created.")
    led = records.ledger()
    problem = approvals.check_bill(bill, led["balances"], set(led["paid_bills"]))
    if problem:
        return f"REFUSED: {problem}. No request was created."
    req, new = approvals.create("request_bill_payment", {"bill_id": bid},
                                f"pay {bid} {bill['payee']} {_money(bill['amount'])}", run.request)
    run.pending.append(req["id"])
    return (f"PENDING: request {req['id']} to pay [{bid}] {bill['payee']} {_money(bill['amount'])} from "
            f"{bill['envelope']} is saved{'' if new else ' (it was already waiting)'}. It waits for the owner's "
            "approval. Nothing has been paid.")


TOOLS = {f.__name__: f for f in (search_rules, get_envelopes, find_transactions, list_bills, request_transfer,
                                 request_bill_payment)}


def dispatch(name, args, run):
    if name not in TOOLS:
        return f"ERROR: there is no tool named {name!r}."
    if name in run.down:                                   # simulated outage: --down <tool>
        return f"ERROR: the {name} service is unavailable right now. Tell the owner; do not guess its answer."
    try:
        return TOOLS[name](args if isinstance(args, dict) else {}, run)
    except Exception as e:                                 # real outage: Ollama down, index missing, bad file
        if type(e).__name__ == "BudgetExceeded":
            raise
        return f"ERROR: {name} failed ({type(e).__name__}: {e})."
