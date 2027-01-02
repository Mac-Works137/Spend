# Spec: Add Expense

## Overview
Let signed-in users record an expense. `/expenses/add` is a stub that returns plain
text, so the only expenses in the app today are the demo user's seeded ones, and
every new account stays at "No expenses yet." This step adds a form for the amount,
category, date and an optional description, validates it on the server, stores the
expense for the signed-in user and returns them to their profile, where the stats,
transactions and category totals already read from the database. It is the first of
the three expense steps: editing (Step 8) and deleting (Step 9) need expenses that
users have created themselves.

## Depends on
- Step 1 — Database setup (`expenses` table, `get_db()`, the fixed category list)
- Step 3 — Login and logout (`session["user_id"]`, `login_required`)
- Step 5 — Backend routes for profile page (`/profile` shows the saved expenses)
- Step 6 — Date filter for profile page (`is_iso_date()`)

## Routes
- `GET /expenses/add` — show the add-expense form (replaces the stub) — logged-in
- `POST /expenses/add` — validate input, store the expense, redirect to `/profile` — logged-in

Both methods are handled by the existing `add_expense()` function.

| Case | Response |
|---|---|
| `GET`, signed in | 200, form with today's date filled in and no category chosen |
| `POST`, valid input | Store the expense, flash "Expense added.", 302 redirect to `url_for('profile')` |
| `POST`, invalid input | Re-render the form with one error, status 400, and store nothing |
| Signed out, either method | 302 redirect to `url_for('login')`, and store nothing |
| Session holds the id of a user that no longer exists | Clear the session, 302 redirect to `url_for('login')` |

Validation, checked in this order. Show only the first error:

| Field | Rule | Error message |
|---|---|---|
| `amount`, `category`, `date` | All present after trimming | "Amount, category and date are required." |
| `amount` | Digits with up to 2 decimal places, from 0.01 to 9,999,999.99 | "Please enter an amount between 0.01 and 9,999,999.99, with up to 2 decimal places." |
| `category` | Exactly one of the seven fixed categories | "Please choose a category from the list." |
| `date` | A real date in `YYYY-MM-DD` form | "Please enter a valid date." |
| `description` | Optional, at most 200 characters after trimming | "Description must be 200 characters or fewer." |

Future dates are allowed, so that users can record upcoming bills. The seeded demo
data can already contain them.

## Database changes
No database changes. The `expenses` table in `database/db.py` already has `user_id`,
`amount`, `category`, `date`, a nullable `description` and `created_at`.

Two additions are needed in `database/db.py`:
- `CATEGORIES` — the fixed list from Step 1, in this order: Food, Transport, Bills,
  Health, Entertainment, Shopping, Other
- `create_expense(user_id, amount, category, expense_date, description=None)` —
  inserts the expense and returns the new id. It always closes its connection. It is
  not called `add_expense`, because the route function in `app.py` has that name

## Templates
- **Create:**
  - `templates/add_expense.html` — one card holding a `method="post"` form whose
    action is `url_for('add_expense')`:
    - Amount (₹): `type="number"` with `min="0.01"`, `max="9999999.99"` and `step="0.01"`
    - Category: a `<select>` with an empty "Choose a category" option, then the
      options from `CATEGORIES`
    - Date: `type="date"`
    - Description: `type="text"`, `maxlength="200"`, labelled as optional
    - An "Add expense" button and a "Cancel" link to `url_for('profile')`
    - Any error above the fields, with `role="alert"`
- **Modify:**
  - `templates/profile.html` — add an "Add expense" link to `url_for('add_expense')`
    in the user card, and show flashed success messages at the top of the page

## Files to change
- `app.py` — implement `add_expense()` and accept POST, add a validation helper, and
  move the route out of the placeholder section
- `database/db.py` — as above
- `templates/profile.html` — as above
- `static/css/profile.css` — position the new link and the success message
- `CLAUDE.md` — mark `GET /expenses/add` as implemented, add a `POST /expenses/add`
  row, and list the new stylesheet

## Files to create
- `templates/add_expense.html`
- `static/css/add_expense.css` — page styles, with classes prefixed `add-expense-`
- `tests/test_add_expense.py` — covers the behaviour above, using the existing
  fixtures in `tests/conftest.py`

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug (no authentication changes in this step)
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- Follow the `frontend-design` skill in `.claude/skills/` for the page's look and layout
- All SQL stays in `database/db.py`, never in `app.py`
- Use `url_for()` for every internal link, form action and redirect
- Take `user_id` only from the session. Ignore any `user_id` sent in the form or URL
- Validate on the server, even though the form has HTML validation
- Check the amount's text before converting it. `float()` also accepts `nan`, `inf`
  and `1e5`, which must be rejected
- Reuse `is_iso_date()` for the date
- Trim whitespace from every field, and store a blank description as `NULL`, which the
  profile page shows as "—"
- After an error, keep all the submitted values in the form, including the category
- Redirect after a successful POST, so refreshing does not add the expense twice
- Check that the user still exists before inserting, as `/profile` does. Otherwise the
  foreign key constraint causes a 500
- Pass `user=build_user_card(user)` to the template, so the navbar shows the name
- Leave Jinja autoescaping on: the submitted values are user input
- The form must work without JavaScript, with visible labels and a visible focus style
- No inline styles
- Do not change the "Sign out" or profile link markup in `base.html`. Tests match it exactly
- Tests must use a temporary database, never `expense_tracker.db`
- Do not implement editing or deleting expenses, custom categories, receipts, recurring
  expenses or other currencies — they are outside this step

## Definition of done
- [ ] The profile page has an "Add expense" link that opens the form
- [ ] The form opens with today's date filled in, no category chosen and all seven categories listed
- [ ] Adding a valid expense returns to `/profile`, which shows "Expense added." and the new expense
- [ ] The total spent, transaction count and category totals all include the new expense
- [ ] The success message disappears on refresh, and refreshing does not add the expense again
- [ ] A new user's first expense replaces "No expenses yet." in both sections
- [ ] An expense with no description, or only spaces, is saved and shows "—"
- [ ] A blank amount, category or date sent directly (for example with `curl`) shows the "required" error with status 400
- [ ] The amounts `0`, `-5`, `abc`, `nan`, `inf`, `1e5`, `10.999` and `10000000` each show the amount error with status 400
- [ ] The amounts `0.01` and `9999999.99` are accepted
- [ ] A category that is not in the list, including `food` in lowercase, shows the category error with status 400
- [ ] The dates `2026-02-30`, `hello` and `20261108` each show the date error with status 400
- [ ] A 201-character description is rejected with status 400, and a 200-character one is accepted
- [ ] No invalid submission adds a row to `expenses`
- [ ] After an error, the submitted values are still in the form
- [ ] A description containing `<script>` appears as plain text on the profile page
- [ ] Sending another user's `user_id` in the form still saves the expense to the signed-in user
- [ ] Opening or submitting `/expenses/add` while signed out redirects to `/login` and saves nothing
- [ ] Submitting the form after the signed-in user's row is deleted redirects to `/login` without an error
- [ ] The form and the profile page look right and do not scroll sideways at 320, 375, 768 and 1200px wide
- [ ] `pytest` passes and leaves `expense_tracker.db` unchanged
