# SplitEase 💸

A full-stack expense splitter with real accounts. Built with Flask + SQLite —
same stack CS50's Finance problem set uses, so the patterns should look familiar.

## Features
- Sign up / log in (passwords hashed with Werkzeug, sessions via Flask)
- Create groups (trips, apartments, dinners) with a fun emoji picker
- Add people and expenses to a group
- Automatic balance calculation (who's owed, who owes)
- "Settle up" screen: minimum number of transactions to zero everyone out (a real graph/greedy algorithm — great to talk about in an interview)

## How to run it

1. **Unzip** the folder wherever you keep projects.

2. **Open a terminal** in the `splitease` folder.

3. **Install dependencies:**
   ```
   pip install -r requirements.txt
   ```
   (If `pip` doesn't work, try `pip3`.)

4. **Run the app:**
   ```
   python app.py
   ```
   (Or `python3 app.py` on Mac/Linux.)

   The first time you run it, it will print "Database initialized." and
   create a `splitease.db` file — that's your whole database, no setup needed.

5. **Open your browser** to the address it prints — usually:
   ```
   http://127.0.0.1:5000
   ```

6. Click **Sign up**, create an account, then create a group and start adding
   expenses.

## File map (where everything lives)

```
splitease/
├── app.py              ← all routes/logic (auth, groups, expenses)
├── helpers.py           ← login_required decorator + the balance/settle-up math
├── schema.sql            ← database tables
├── requirements.txt     ← what to pip install
├── templates/
│   ├── layout.html      ← shared header/nav/flash messages
│   ├── login.html
│   ├── register.html
│   ├── dashboard.html    ← list of your groups + "new group" modal
│   └── group.html        ← the main screen: add people, add expenses, balances
└── static/
    └── style.css         ← all the visual styling
```

## Things worth testing (and where to fix them if something's off)

- **Wrong balances?** → the math lives in `helpers.py`, in `compute_balances()`
  and `settle_up()`.
- **Want unequal splits (not just even-split)?** → currently `add_expense()`
  in `app.py` divides the amount evenly across everyone checked. You'd add a
  per-person amount input in `group.html` and read it in `add_expense()`.
- **Styling tweaks** → everything is in `static/style.css`, using CSS
  variables at the top (`--purple`, `--pink`, etc.) — change those to
  re-theme the whole app in one go.
- **Want to invite other real users to a group** instead of typing names? →
  that would mean linking `members` rows to `users` rows and adding an
  invite flow — a good "v2" feature to add once the core works.

## Known limitations (be upfront about these if asked in an interview)
- Only the group's creator can see/edit it — no shared multi-user access yet.
- No password reset flow.
- SQLite is great for a single-file demo/portfolio project but you'd swap to
  Postgres for anything with real concurrent users.

Test it, break it, and tell me what you want fixed or added next.
