# Spec: Login and Logout

## Overview
Let registered users sign in and out. `GET /login` already renders a form that
posts to `/login`, but the route only accepts GET, so submitting it returns a
405, and `/logout` is a stub that returns plain text. This step checks the
submitted email and password against the `users` table, remembers the signed-in
user in Flask's signed session cookie, clears it on logout, and makes the navbar
reflect whether someone is signed in. It follows registration (Step 2), which
creates the accounts, and comes before the profile page (Step 4) and the expense
pages (Steps 7–9), which need to know who is signed in.

## Depends on
- Step 1 — Database setup (`users` table, `get_db()`)
- Step 2 — Registration (`create_user()`, `app.secret_key`, the success message on `/login`)

## Routes
- `GET /login` — show the sign-in form (already implemented) — public
- `POST /login` — check credentials and start a session — public
- `GET /logout` — end the session and redirect to `/login` — public, safe to visit when signed out

`POST /login` behaviour:

| Case | Response |
|---|---|
| Correct email and password | Store the user id in the session, 302 redirect to `url_for('landing')` |
| Missing or blank email or password | Re-render form with "Email and password are required.", status 400 |
| Unknown email, or wrong password | Re-render form with "Incorrect email or password.", status 401 |

Other behaviour:
- `GET /logout` clears the session, flashes "You have been signed out." and
  redirects to `url_for('login')`. Visiting it while signed out does the same.
- A signed-in user who opens or submits `/login` or `/register` is redirected to
  `url_for('landing')`.
- Login redirects to the landing page because `/profile` is still a stub. Step 4
  can change the destination.

## Database changes
No database changes. The `users` table in `database/db.py` already has the
`email` and `password_hash` columns this step needs.

One new helper is needed in `database/db.py`:
- `get_user_by_email(email)` — returns the matching `users` row, or `None`. The
  caller passes a trimmed, lowercased email. It always closes its connection.

## Templates
- **Create:** none
- **Modify:**
  - `templates/base.html` — when signed in, replace "Sign in" and "Get started"
    in the navbar with one "Sign out" link to `url_for('logout')`. Give it the
    `nav-cta` class, because `style.css` hides other navbar links on small screens
  - `templates/login.html` — refill the email after an error, never the password
  - `templates/landing.html` — hide both "Create free account" links when signed in

## Files to change
- `app.py` — accept POST in `login()`, implement `logout()`, redirect signed-in
  users away from `/login` and `/register`
- `database/db.py` — add `get_user_by_email()`
- `templates/base.html` — as above
- `templates/login.html` — as above
- `templates/landing.html` — as above
- `CLAUDE.md` — add `POST /login` to the route table and mark `GET /logout` as implemented

## Files to create
- `tests/test_login_logout.py` — covers the behaviour above, using the existing
  fixtures in `tests/conftest.py`

## New dependencies
No new dependencies. Use Flask's built-in `session`; do not add Flask-Login.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug; verify them with `check_password_hash`
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- All SQL stays in `database/db.py`, never in `app.py`
- Use `url_for()` for every internal link, form action and redirect
- Store only the user id in the session, under the key `user_id`. The cookie is
  signed but readable, so never put the email, password or hash in it
- Call `session.clear()` before storing the user id at login, and at logout
- Set `SESSION_COOKIE_SAMESITE` to `Lax`
- Use the same message and status for an unknown email and a wrong password, so
  the login form does not reveal which emails are registered
- Trim and lowercase the email before the lookup, as registration does. Do not
  trim the password
- Do not apply the 8-character minimum at login: the demo password `demo123` has
  7 characters
- Never log, flash or re-render the password
- Keep the existing success-message block in `login.html`; the logout message uses it
- Tests must use a temporary database, never `expense_tracker.db`
- Do not implement `/profile`, any expense route, a login-required check,
  "remember me" or password reset — they are outside this step

## Definition of done
- [ ] Signing in as `demo@spendly.com` with `demo123` redirects to the landing page
- [ ] A newly registered user can sign in with the password they chose
- [ ] Signing in works when the email is typed in different letter case or with spaces around it
- [ ] A wrong password and an unknown email show the same error, both with status 401
- [ ] A blank email or password sent directly (for example with `curl`) shows an error with status 400
- [ ] After an error, the email is still filled in and the password is empty
- [ ] When signed in, the navbar shows only "Sign out", including at a 375px wide screen
- [ ] When signed out, the navbar shows "Sign in" and "Get started" as before
- [ ] The landing page shows "Create free account" links only when signed out
- [ ] The user stays signed in when moving between pages and refreshing
- [ ] Signing out redirects to `/login` with a message that disappears on refresh, and the navbar returns to signed out
- [ ] Visiting `/logout` while signed out causes no error
- [ ] Opening `/login` or `/register` while signed in redirects to the landing page
- [ ] `pytest` passes, including the Step 2 tests, and leaves `expense_tracker.db` unchanged
