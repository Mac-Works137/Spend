# Spec: Date Filter for Profile Page

## Overview
Let signed-in users limit the profile page to a date range. Since Step 5, `/profile`
has shown real data, but always for all time, so there is no way to answer "how much
did I spend last month?". This step adds a small form with a start and an end date.
The summary stats, recent transactions and category totals all follow the chosen
range, so the three sections always agree with each other. The range is kept in the
URL, so a filtered page can be refreshed or bookmarked. It comes before the add,
edit and delete steps (7–9), which will give users more expenses to look through.

## Depends on
- Step 1 — Database setup (`expenses.date`, stored as `YYYY-MM-DD` text)
- Step 3 — Login and logout (`session["user_id"]`, `login_required`)
- Step 4 — Profile page design (`profile.html`, `profile.css`)
- Step 5 — Backend routes for profile page (the expense helpers in `database/db.py`)

## Routes
No new routes. The existing route accepts two optional query parameters:
- `GET /profile?from=YYYY-MM-DD&to=YYYY-MM-DD` — render the user's data for the range — logged-in

| Case | Response |
|---|---|
| Neither date given, or both blank | 200, all-time data, exactly as before |
| Only `from` | 200, expenses on or after that date |
| Only `to` | 200, expenses on or before that date |
| Both, with `from` on or before `to` | 200, expenses in the range, including both end dates |
| Either value is not a real date in `YYYY-MM-DD` form | 400, all-time data with "Please enter valid dates." |
| `from` is after `to` | 400, all-time data with "The start date must be on or before the end date." |
| Signed out, with or without dates | 302 redirect to `url_for('login')`, as before |

If a date is invalid, show only the "valid dates" message and do not compare the two.

What the range changes:

| Section | With a valid range |
|---|---|
| User card | Unchanged |
| Total spent, Transactions | Sum and count of all the expenses in the range |
| Top category | Category with the highest total in the range, or "—" if there are none |
| Recent transactions | The 10 newest expenses in the range, in the same order as before |
| Spending by category | Total per category in the range, in the same order as before |

## Database changes
No database changes. `expenses.date` already holds `YYYY-MM-DD` text, which sorts and
compares in date order.

Three existing helpers in `database/db.py` gain optional arguments. Both default to
`None`, meaning no limit on that side, so existing calls keep working:
- `get_expense_stats(user_id, date_from=None, date_to=None)`
- `get_recent_expenses(user_id, limit=10, date_from=None, date_to=None)`
- `get_category_totals(user_id, date_from=None, date_to=None)`

## Templates
- **Create:** none
- **Modify:**
  - `templates/profile.html`
    - Add a filter form between the user card and the stats. It uses `method="get"`
      and `action="{{ url_for('profile') }}"`, with two labelled
      `<input type="date">` fields named `from` and `to`, and an "Apply" button
    - Keep the submitted values in the fields, including after an error
    - Show a "Clear" link to `url_for('profile')` whenever either field has a value
    - Show the error message inside the form's card, with `role="alert"`
    - When a valid range has no expenses, show "No expenses in this period." in both
      sections. Without a range, keep "No expenses yet."

## Files to change
- `app.py` — read and validate the dates in a helper, and pass them to the `build_*`
  functions
- `database/db.py` — as above
- `templates/profile.html` — as above
- `static/css/profile.css` — styles for the filter form, prefixed `profile-filter`
- `tests/test_profile.py` — add tests for the behaviour above
- `CLAUDE.md` — mention the optional date range in the `GET /profile` row

## Files to create
None.

## New dependencies
No new dependencies. Use the browser's native date inputs, not a date picker library.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only. Pass the dates as `?` values and never build SQL from
  user input
- Passwords hashed with werkzeug (no authentication changes in this step)
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- Follow the `frontend-design` skill in `.claude/skills/` for the form's look and layout
- All SQL stays in `database/db.py`, and filtering happens in SQL, not in Python
- Every expense query must still filter by `user_id`, taken only from the session
- Validate on the server, even though the browser checks date inputs
- Accept only the exact `YYYY-MM-DD` form. On newer Python versions
  `date.fromisoformat()` also accepts forms such as `20261108`, so check that the
  parsed date's `isoformat()` equals the submitted text
- Trim whitespace from both values, and treat a blank value as not given
- Leave Jinja autoescaping on: the submitted values are shown again in the form
- The form must work without JavaScript, and its fields must have visible labels and
  a visible focus style
- No inline styles
- Tests must use a temporary database, never `expense_tracker.db`
- Do not add preset ranges such as "This month", category filters, pagination, or
  adding, editing or deleting expenses — they are outside this step

## Definition of done
- [ ] `/profile` without dates shows the same data as before, with both date fields empty and no "Clear" link
- [ ] On a freshly seeded database, filtering the demo user from the 8th to the 16th of the seeded month shows ₹2,820.00 spent, 3 transactions and top category Bills
- [ ] That filtered page lists only the Bills, Health and Entertainment expenses, in both the transactions and the category totals
- [ ] Expenses dated exactly on the start or end date are included
- [ ] Using the same date for start and end shows only that day's expenses
- [ ] Filling in only one of the dates limits only that side
- [ ] With more than 10 expenses in the range, the 10 newest are listed, while the total and count include all of them
- [ ] A range with no expenses shows ₹0.00, 0 transactions, "—" as top category and "No expenses in this period." in both sections
- [ ] After applying a filter, the dates stay in the fields and the URL, and refreshing keeps the same results
- [ ] "Clear" returns to the all-time page
- [ ] `/profile?from=2026-02-30`, `?from=hello` and `?from=20261108` each show "Please enter valid dates." with status 400
- [ ] A start date after the end date shows its error with status 400, and both dates stay in the fields
- [ ] A `<script>` tag in `from` or `to` appears as plain text in the page source and does not run
- [ ] A filtered page never shows another user's expenses
- [ ] Visiting `/profile?from=2026-11-01` while signed out redirects to `/login`
- [ ] The form looks right and the page does not scroll sideways at 320, 375, 768 and 1200px wide
- [ ] `pytest` passes and leaves `expense_tracker.db` unchanged
