# Spec: Backend Routes for Profile Page

## Overview
Connect the profile page to the database. Step 4 built the full `/profile` layout
with hardcoded data, so every signed-in user currently sees the same "Demo User"
and the same eight expenses. This step replaces that placeholder data with queries
for the signed-in user: their details, summary stats, recent transactions and
category totals. It also handles accounts with no expenses, which the hardcoded
page never had to show. It comes before the add, edit and delete steps (7–9), so
that changes made there appear on a page that already reads real data.

## Depends on
- Step 1 — Database setup (`users` and `expenses` tables, `get_db()`)
- Step 2 — Registration (`create_user()`)
- Step 3 — Login and logout (`session["user_id"]`)
- Step 4 — Profile page design (`profile.html`, `profile.css`, `login_required`)

## Routes
No new routes. The existing route changes behaviour:
- `GET /profile` — render the signed-in user's own data — logged-in

| Case | Response |
|---|---|
| Signed out | 302 redirect to `url_for('login')`, as before |
| Signed in, with expenses | 200, showing that user's data |
| Signed in, no expenses | 200, with zero stats and empty-state messages |
| Session holds the id of a user that no longer exists | Clear the session, 302 redirect to `url_for('login')` |

What the page shows:

| Section | Data |
|---|---|
| User card | Name, email, initials, and month and year of `created_at` ("November 2026") |
| Total spent | Sum of all the user's expenses, all time |
| Transactions | Count of all the user's expenses, not only the rows listed |
| Top category | Category with the highest total, or "—" when there are no expenses |
| Recent transactions | The 10 newest expenses, by `date` then `id`, both descending |
| Spending by category | All-time total per category used, largest first, ties in name order |

## Database changes
No database changes. The existing `users` and `expenses` columns are sufficient.

New read-only helpers are needed in `database/db.py`. Each always closes its
connection:
- `get_user_by_id(user_id)` — the matching `users` row, or `None`
- `get_expense_stats(user_id)` — one row with `total_spent` and
  `transaction_count`, both 0 when there are no expenses
- `get_recent_expenses(user_id, limit=10)` — the newest expenses in the order above
- `get_category_totals(user_id)` — rows with `name` and `total` in the order above

## Templates
- **Create:** none
- **Modify:**
  - `templates/profile.html` — show "No expenses yet." in place of the
    transactions table and of the category list when they are empty, and "—" for an
    expense with no description. Keep the rest of the markup unchanged

## Files to change
- `app.py` — remove the `PROFILE_*` constants and build the page from the helpers
- `database/db.py` — add the four helpers
- `templates/profile.html` — as above
- `static/css/profile.css` — add a `.profile-empty` style for the empty messages
- `tests/test_profile.py` — the `signed_in` fixture has no user row, so create a
  real user and expenses, and replace the assertions on hardcoded values
- `CLAUDE.md` — update the `GET /profile` row, which says "hardcoded data"

## Files to create
None.

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug (no authentication changes in this step)
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- All SQL stays in `database/db.py`, never in `app.py`
- Every expense query must filter by `user_id`, taken only from the session and
  never from the URL, query string or a form
- Calculate totals, counts and ordering in SQL, not by looping over rows in Python
- Never pass `password_hash` to the template. Build the `user` dict from only the
  fields the page shows
- Keep the template variable names `user`, `stats`, `transactions` and
  `categories`. `base.html` uses `user.name` in the navbar
- Put date and initials formatting in small helper functions in `app.py`, so the
  route only fetches data and renders
- Show dates as "8 Nov 2026", with no leading zero. Do not use `%-d`, which fails
  on Windows
- Initials are the first letters of the first and last words of the name,
  uppercase, or one letter for a single-word name
- Leave Jinja autoescaping on: names and descriptions are user input
- No inline styles
- Tests must use a temporary database, never `expense_tracker.db`
- Do not implement adding, editing or deleting expenses, date filters or
  pagination — they are outside this step

## Definition of done
- [ ] Signing in as `demo@spendly.com` shows the demo user's name, email, initials "DU" and the month the account was created
- [ ] On a freshly seeded database, the demo user sees ₹7,844.50 spent, 8 transactions and top category Shopping
- [ ] A newly registered user sees their own name, ₹0.00, 0 transactions, "—" as top category and "No expenses yet." in both sections
- [ ] Two users with different expenses each see only their own rows and totals
- [ ] A user with more than 10 expenses sees only the 10 newest, while the total and count include all of them
- [ ] Transactions are newest first, and expenses on the same date show the latest added first
- [ ] Category totals are largest first and add up to the total spent
- [ ] An expense with no description shows "—", not "None"
- [ ] A name or description containing `<script>` appears as plain text
- [ ] Deleting a signed-in user's row and reloading `/profile` redirects to `/login` without an error or a redirect loop
- [ ] Visiting `/profile` while signed out still redirects to `/login`
- [ ] The empty page looks right at a 375px wide screen
- [ ] No `PROFILE_*` constants remain in `app.py`
- [ ] `pytest` passes and leaves `expense_tracker.db` unchanged
