# records.py -- Block 4 (memory): the household's own records and the live ledger.
# data/*.json is the starting point (invented). state/ledger.json is the LIVE memory: balances and paid bills after
# every approved action. Reads go through the ledger, so the agent sees the effect of an approved transfer.
import json
import config


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def envelopes_seed():
    return _read(config.ENVELOPES_PATH)


def transactions():
    return _read(config.TRANSACTIONS_PATH)


def bills_seed():
    return _read(config.BILLS_PATH)


def ledger():
    """The live state; created from data/ the first time it is needed."""
    if config.LEDGER_PATH.exists():
        return _read(config.LEDGER_PATH)
    return {"balances": {e["id"]: e["balance"] for e in envelopes_seed()},
            "paid_bills": [b["id"] for b in bills_seed() if b["status"] == "paid"],
            "history": []}


def save_ledger(led):
    config.STATE_DIR.mkdir(parents=True, exist_ok=True)
    config.LEDGER_PATH.write_text(json.dumps(led, indent=1), encoding="utf-8")


def envelopes():
    led = ledger()
    rows = envelopes_seed()
    for e in rows:
        e["balance"] = round(led["balances"].get(e["id"], e["balance"]), 2)
    return rows


def bills():
    paid = set(ledger()["paid_bills"])
    rows = bills_seed()
    for b in rows:
        b["status"] = "paid" if b["id"] in paid else "unpaid"
    return rows


def find_envelope(name_or_id):
    """Accept an id (E-GROC) or a name (groceries, 'dining out')."""
    key = str(name_or_id or "").strip().lower()
    for e in envelopes():
        if key in (e["id"].lower(), e["name"].lower()) or (len(key) >= 4 and key in e["name"].lower()):
            return e
    return None
