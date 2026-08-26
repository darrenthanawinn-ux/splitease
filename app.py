import sqlite3
import os

from flask import Flask, flash, redirect, render_template, request, session, url_for, g
from werkzeug.security import check_password_hash, generate_password_hash

from helpers import login_required, usd, compute_balances, settle_up

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-this-in-production")

app.jinja_env.filters["usd"] = usd

DB_PATH = os.path.join(os.path.dirname(__file__), "splitease.db")


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(exception):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(DB_PATH)
    with open(os.path.join(os.path.dirname(__file__), "schema.sql")) as f:
        db.executescript(f.read())
    db.close()


# Emoji options for new groups — keeps it fun, not just a form field
GROUP_EMOJIS = ["✈️", "🏖️", "🍕", "🏠", "🎉", "🚗", "⛰️", "🎓"]


@app.after_request
def after_request(response):
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return response


# ---------- AUTH ----------

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        confirmation = request.form.get("confirmation", "")

        if not username:
            flash("Give yourself a username.", "error")
            return render_template("register.html")
        if not password or len(password) < 6:
            flash("Password needs to be at least 6 characters.", "error")
            return render_template("register.html")
        if password != confirmation:
            flash("Passwords don't match.", "error")
            return render_template("register.html")

        db = get_db()
        existing = db.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
        if existing:
            flash("That username is already taken.", "error")
            return render_template("register.html")

        db.execute(
            "INSERT INTO users (username, hash) VALUES (?, ?)",
            (username, generate_password_hash(password)),
        )
        db.commit()

        user = db.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
        session["user_id"] = user["id"]
        session["username"] = username
        flash(f"Welcome aboard, {username}! 🎉", "success")
        return redirect(url_for("dashboard"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    session.clear()

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        db = get_db()
        user = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()

        if user is None or not check_password_hash(user["hash"], password):
            flash("Wrong username or password.", "error")
            return render_template("login.html")

        session["user_id"] = user["id"]
        session["username"] = user["username"]
        return redirect(url_for("dashboard"))

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out. See you soon!", "success")
    return redirect(url_for("login"))


# ---------- DASHBOARD ----------

@app.route("/")
@login_required
def dashboard():
    db = get_db()
    groups = db.execute(
        "SELECT * FROM groups WHERE owner_id = ? ORDER BY created_at DESC",
        (session["user_id"],),
    ).fetchall()

    # Attach a quick "total spent" number to each group for the card view
    groups_with_totals = []
    for grp in groups:
        total = db.execute(
            "SELECT COALESCE(SUM(amount), 0) as total FROM expenses WHERE group_id = ?",
            (grp["id"],),
        ).fetchone()["total"]
        groups_with_totals.append({**dict(grp), "total": total})

    return render_template("dashboard.html", groups=groups_with_totals, emojis=GROUP_EMOJIS)


@app.route("/create_group", methods=["POST"])
@login_required
def create_group():
    name = request.form.get("name", "").strip()
    emoji = request.form.get("emoji", "✈️")

    if not name:
        flash("Give your group a name.", "error")
        return redirect(url_for("dashboard"))

    db = get_db()
    db.execute(
        "INSERT INTO groups (name, owner_id, emoji) VALUES (?, ?, ?)",
        (name, session["user_id"], emoji),
    )
    db.commit()
    flash(f"Created \"{name}\"!", "success")
    return redirect(url_for("dashboard"))


# ---------- GROUP DETAIL ----------

def get_owned_group_or_404(group_id):
    db = get_db()
    grp = db.execute(
        "SELECT * FROM groups WHERE id = ? AND owner_id = ?",
        (group_id, session["user_id"]),
    ).fetchone()
    return grp


@app.route("/group/<int:group_id>")
@login_required
def group_detail(group_id):
    db = get_db()
    grp = get_owned_group_or_404(group_id)
    if grp is None:
        flash("Group not found.", "error")
        return redirect(url_for("dashboard"))

    members = db.execute(
        "SELECT * FROM members WHERE group_id = ? ORDER BY name", (group_id,)
    ).fetchall()

    expenses = db.execute(
        """SELECT expenses.*, members.name as payer_name
           FROM expenses JOIN members ON expenses.paid_by = members.id
           WHERE expenses.group_id = ? ORDER BY expenses.created_at DESC""",
        (group_id,),
    ).fetchall()

    # Build the data structure compute_balances needs
    expenses_with_splits = []
    for exp in expenses:
        splits = db.execute(
            "SELECT member_id, share_amount FROM expense_splits WHERE expense_id = ?",
            (exp["id"],),
        ).fetchall()
        expenses_with_splits.append({
            "paid_by": exp["paid_by"],
            "amount": exp["amount"],
            "splits": {s["member_id"]: s["share_amount"] for s in splits},
        })

    balances = compute_balances(members, expenses_with_splits)
    id_to_name = {m["id"]: m["name"] for m in members}
    transactions = settle_up(balances, id_to_name)

    balances_named = [
        {"name": id_to_name[mid], "balance": bal} for mid, bal in balances.items()
    ]

    return render_template(
        "group.html",
        group=grp,
        members=members,
        expenses=expenses,
        balances=balances_named,
        transactions=transactions,
    )


@app.route('/group/<int:group_id>/add_member', methods=['POST'])
def add_member(group_id):
    # Get what the user typed in the input box (check your HTML input's name attribute!)
    raw_input = request.form.get('member_name', '') 
    
    # Split by comma and clean up whitespace
    names = [name.strip() for name in raw_input.split(',') if name.strip()]
    
    # Loop through each individual name and insert them separately
    for name in names:
        db.execute("INSERT INTO members (name, group_id) VALUES (?, ?)", (name, group_id))
    
    db.commit()
    return redirect(url_for('group_detail', group_id=group_id))


@app.route("/group/<int:group_id>/add_expense", methods=["POST"])
@login_required
def add_expense(group_id):
    grp = get_owned_group_or_404(group_id)
    if grp is None:
        flash("Group not found.", "error")
        return redirect(url_for("dashboard"))

    db = get_db()
    description = request.form.get("description", "").strip()
    amount_raw = request.form.get("amount", "")
    paid_by = request.form.get("paid_by", "")
    split_with = request.form.getlist("split_with")  # list of member ids (strings)

    try:
        amount = float(amount_raw)
    except ValueError:
        flash("Enter a valid amount.", "error")
        return redirect(url_for("group_detail", group_id=group_id))

    if not description or amount <= 0 or not paid_by or not split_with:
        flash("Fill in description, amount, payer, and who's splitting it.", "error")
        return redirect(url_for("group_detail", group_id=group_id))

    share = round(amount / len(split_with), 2)

    cursor = db.execute(
        "INSERT INTO expenses (group_id, description, amount, paid_by) VALUES (?, ?, ?, ?)",
        (group_id, description, amount, int(paid_by)),
    )
    expense_id = cursor.lastrowid

    for member_id in split_with:
        db.execute(
            "INSERT INTO expense_splits (expense_id, member_id, share_amount) VALUES (?, ?, ?)",
            (expense_id, int(member_id), share),
        )

    db.commit()
    flash("Expense added!", "success")
    return redirect(url_for("group_detail", group_id=group_id))


@app.route("/group/<int:group_id>/delete_expense/<int:expense_id>", methods=["POST"])
@login_required
def delete_expense(group_id, expense_id):
    grp = get_owned_group_or_404(group_id)
    if grp is None:
        flash("Group not found.", "error")
        return redirect(url_for("dashboard"))

    db = get_db()
    db.execute("DELETE FROM expense_splits WHERE expense_id = ?", (expense_id,))
    db.execute("DELETE FROM expenses WHERE id = ? AND group_id = ?", (expense_id, group_id))
    db.commit()
    flash("Expense removed.", "success")
    return redirect(url_for("group_detail", group_id=group_id))


@app.route("/group/<int:group_id>/delete", methods=["POST"])
@login_required
def delete_group(group_id):
    grp = get_owned_group_or_404(group_id)
    if grp is None:
        flash("Group not found.", "error")
        return redirect(url_for("dashboard"))

    db = get_db()
    expense_ids = [row["id"] for row in db.execute(
        "SELECT id FROM expenses WHERE group_id = ?", (group_id,)
    ).fetchall()]
    for eid in expense_ids:
        db.execute("DELETE FROM expense_splits WHERE expense_id = ?", (eid,))
    db.execute("DELETE FROM expenses WHERE group_id = ?", (group_id,))
    db.execute("DELETE FROM members WHERE group_id = ?", (group_id,))
    db.execute("DELETE FROM groups WHERE id = ?", (group_id,))
    db.commit()
    flash("Group deleted.", "success")
    return redirect(url_for("dashboard"))


if __name__ == "__main__":
    if not os.path.exists(DB_PATH):
        init_db()
        print("Database initialized.")
    app.run(debug=True)
