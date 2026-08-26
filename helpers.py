from functools import wraps
from flask import session, redirect, url_for


def login_required(f):
    """Decorate routes to require login (borrowed from CS50 finance style)."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if session.get("user_id") is None:
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated_function


def usd(value):
    """Format value as USD-style currency string for Jinja filter."""
    return f"${value:,.2f}"


def compute_balances(members, expenses_with_splits):
    """
    members: list of sqlite3.Row with 'id' and 'name'
    expenses_with_splits: list of dicts:
        {"paid_by": member_id, "amount": float, "splits": {member_id: share_amount}}

    Returns dict: {member_id: net_balance}
        positive balance = this person is owed money
        negative balance = this person owes money
    """
    balance = {m["id"]: 0.0 for m in members}

    for exp in expenses_with_splits:
        # The payer fronted the full amount
        balance[exp["paid_by"]] += exp["amount"]
        # Each participant owes their share
        for member_id, share in exp["splits"].items():
            balance[member_id] -= share

    # Round to avoid floating point dust like 0.0000000002
    return {k: round(v, 2) for k, v in balance.items()}


def settle_up(balances, id_to_name):
    """
    Greedy debt-simplification algorithm.
    balances: {member_id: net_balance}
    Returns list of (debtor_name, creditor_name, amount) transactions that
    settle all debts with the minimum number of transfers.
    """
    creditors = []  # people owed money (positive balance)
    debtors = []    # people who owe money (negative balance)

    for member_id, bal in balances.items():
        if bal > 0.01:
            creditors.append([member_id, bal])
        elif bal < -0.01:
            debtors.append([member_id, -bal])  # store as positive "owes" amount

    transactions = []
    i, j = 0, 0
    while i < len(debtors) and j < len(creditors):
        debtor_id, debt_amt = debtors[i]
        creditor_id, credit_amt = creditors[j]

        pay_amount = min(debt_amt, credit_amt)
        transactions.append((id_to_name[debtor_id], id_to_name[creditor_id], round(pay_amount, 2)))

        debtors[i][1] -= pay_amount
        creditors[j][1] -= pay_amount

        if debtors[i][1] < 0.01:
            i += 1
        if creditors[j][1] < 0.01:
            j += 1

    return transactions
