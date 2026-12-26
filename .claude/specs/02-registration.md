# Spec: Registration

## Overview
Make the existing registration page work. `GET /register` already renders a form
that posts to `/register`, but the route only accepts GET, so submitting it
returns a 405. This step validates the submitted name, email and password,
stores a new user with a hashed password, and sends the user to the sign-in page
with a success message. It follows the database setup in Step 1 and comes before
login and logout in Step 3, which need real accounts to authenticate. Registration
does not log the user in: sessions belong to Step 3.

## Depends on
- Step 1 — Database setup (`users` table, `get_db()`, `init_db()`)

## Routes
- `GET /register` — show the registration form (already implemented) — public
- `POST /register` — validate input, create the user, redirect to `/login` — public

Both methods are handled by the existing `register()` function.

`POST /register` behaviour:

| Case | Response |
|---|---|
| Valid input | Create user, flash a success message, 302 redirect to `url_for('login')` |
| Missing or blank name, email or password | Re-render form with an error, status 400 |
| Email not in a basic `name@domain.tld` shape | Re-render form with an error, status 400 |
| Password shorter than 8 characters | Re-render form with an error, status 400 |
| Email already registered | Re-render form with an error, status 409 |

## Database changes
No database changes. The `users` table in `database/db.py` already has `name`,
`email` (UNIQUE), `password_hash` and `created_at` (defaults to the current time).

One new helper is needed in `database/db.py`:
- `create_user(name, email, password)` — hashes the password, inserts the user
  and returns the new id. It lets `sqlite3.IntegrityError` propagate when the
  email is already taken, and always closes its connection.

## Templates
- **Create:** none
- **Modify:**
  - `templates/register.html` — change the form action to `url_for('register')`,
    refill name and email after an error (never the password), add
    `minlength="8"` to the password field
  - `templates/login.html` — show flashed success messages above the form

## Files to change
- `app.py` — accept POST in `register()`, set `app.secret_key` (needed by `flash`)
- `database/db.py` — add `create_user()`
- `templates/register.html` — as above
- `templates/login.html` — as above
- `static/css/style.css` — add an `.auth-success` style beside `.auth-error`

## Files to create
- `tests/test_registration.py` — covers the cases in the `POST /register` table

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug (`generate_password_hash`)
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- All SQL stays in `database/db.py`, never in `app.py`
- Use `url_for()` for every internal link, form action and redirect
- Trim whitespace from name and email, and lowercase the email before storing it,
  so `A@x.com` and `a@x.com` count as the same account. Do not trim the password
- Validate on the server even though the form has HTML validation
- Detect duplicate emails by catching `sqlite3.IntegrityError` from the insert,
  not only by checking first, so two simultaneous sign-ups cannot cause a 500
- Read the secret key from the `SECRET_KEY` environment variable, with a
  development-only fallback. Never commit a real secret
- Never log, flash or re-render the password
- Tests must use a temporary database, never `expense_tracker.db`. `app.py` calls
  `init_db()` and `seed_db()` on import, so patch `database.db.DB_PATH` before
  importing `app`
- Do not implement `POST /login`, sessions or `/logout` — they belong to Step 3

## Definition of done
- [ ] Submitting valid details at `/register` redirects to `/login`, which shows a success message
- [ ] The success message disappears when `/login` is refreshed
- [ ] The new row in `users` has the right name, a lowercase email and a `created_at` value
- [ ] `password_hash` holds a werkzeug hash, not the plain password
- [ ] Registering the same email again shows an error and adds no row
- [ ] Registering the same email in different letter case is also rejected
- [ ] A blank or whitespace-only name shows an error and adds no row
- [ ] An invalid email sent directly (for example with `curl`) shows an error and adds no row
- [ ] A 7-character password shows an error, and an 8-character one is accepted
- [ ] After an error, name and email are still filled in and the password is empty
- [ ] `GET /register` still renders the form as before
- [ ] `pytest` passes and leaves `expense_tracker.db` unchanged
