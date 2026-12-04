# Moving money between envelopes
## Transfer limits
One transfer between envelopes may move at most 500 dollars. The amount must be more than 0 and not more than the balance of the source envelope. Money is moved between the owner's own envelopes only: it never leaves the household.
## Emergency Fund is locked
Money never leaves the Emergency Fund through the assistant. Only the owner, in person, can take money out of the Emergency Fund, and only for a real emergency such as a medical bill or an urgent car repair. Moving money into the Emergency Fund is always allowed.
## Covering an overspent envelope
To cover an overspent envelope, take money from Unassigned first, then from Fun. Do not take money from Rent or Utilities, because their bills are fixed.
## Every transfer needs approval
The assistant never moves money by itself. It prepares a transfer request; the owner reviews it with `python main.py approvals` and approves or rejects it. An approved transfer runs exactly once.
