---
name: spendly-page-design
description: >-
  Designs and builds new pages for Spendly, a Flask, Jinja2 and plain CSS
  expense tracker, so they match the existing profile page. Covers design
  tokens, page layout, cards, stats, tables, category badges and bars,
  responsive rules, accessibility and tests. Use when the user asks for a
  "new page", or says "design a page", "build a page", "style this page",
  "dashboard", "add a card or table", "add stats" or "make this match the
  profile page", and for any work on the look or layout of a Spendly template
  or page stylesheet, even if the design system is not mentioned.
---

# Spendly page design

Build every new page so it looks like it shipped with the profile page. Treat `profile.html` and `profile.css` as the reference.

If a value, name or pattern is not in this file, look it up in the codebase. Do not guess. If the codebase contradicts this file, tell the user.

## When to use
Use this skill to create a page, restyle an existing one, or add a card, stat, table, badge or category bar.

Do not use it for work that changes no template or CSS, such as a database-only fix.

## Workflow
### 1. Read the reference
Before writing anything, read `CLAUDE.md`, `templates/base.html`, `static/css/style.css`, and `templates/profile.html` with `static/css/profile.css`.

Note the names you will reuse: the currency macro and its import, the category classes, and how the profile route gets the signed-in user.

### 2. Plan the sections
- List the page's sections and match each one to a pattern under Components.
- Reuse an existing pattern before creating a new one.
- Choose a page prefix in kebab-case, such as `budget-`.

### 3. Build
- **Route:** add it to `app.py`. Put `@login_required` on signed-in pages, below `@app.route` so that Flask registers the protected function.
- **Data:** put all SQL in `database/db.py` and call it from the route.
- **Template:** add it to `templates/`, extending `base.html`.
- **Styles:** give the page its own file in `static/css/`, loaded in the `head` block.
- **Tests:** add pytest tests in `tests/`, following the existing ones. Cover the page loading, its key content and, for signed-in pages, signed-out access.

Use only Flask, SQLite, Jinja2, plain CSS and vanilla JS. Add no frameworks, npm or new pip packages.

### 4. Test and search
Run the tests, then search the new files. Replace `budget` with the page name:

```bash
pytest
grep -nE '#[0-9a-fA-F]{3,8}\b' templates/budget.html static/css/budget.css
grep -nE 'style=|<style' templates/budget.html
```

Fix every hex colour, inline style and `<style>` tag found. Ignore matches that are not colours, such as an `href="#add"` anchor.

### 5. Check in a browser
View the page at 320, 375, 768 and 1200px and compare it with the profile page. If you cannot open a browser, say so instead of reporting the check as done.

## Design tokens
Use the variables defined in `:root` in `style.css`:

| Group | Variables |
| --- | --- |
| Text | `--ink`, `--ink-soft`, `--ink-muted`, `--ink-faint` |
| Surfaces | `--paper` (page background), `--paper-warm`, `--paper-card` (white cards) |
| Accent | `--accent` (dark green), `--accent-light`, `--accent-2` (amber), `--accent-2-light` |
| Danger | `--danger`, `--danger-light` |
| Borders | `--border`, `--border-soft` |
| Radius | `--radius-sm` (6px), `--radius-md` (12px), `--radius-lg` (20px) |
| Fonts | `--font-display` (DM Serif Display), `--font-body` (DM Sans) |
| Categories | `--cat-food`, `--cat-transport`, `--cat-bills`, `--cat-health`, `--cat-entertainment`, `--cat-shopping`, `--cat-other` |

- Use `--font-display` for headings, at weight 400. Use `--font-body` for everything else.
- Never write hex colours in templates or page CSS. Define any new colour as a variable in `:root`, so it can be changed in one place.
- Take font sizes and spacing not listed here from `profile.css`.

## Page layout
Start each template like this:

```html
{% extends "base.html" %}
{% block title %}Budget{% endblock %}
{% block head %}
<link rel="stylesheet" href="{{ url_for('static', filename='css/budget.css') }}">
{% endblock %}
{% block content %}
<div class="budget-page">
  <h1 class="budget-title">Budget</h1>
  <!-- sections -->
</div>
{% endblock %}
```

Match the title wording to other templates. Put page JavaScript in the `scripts` block.

```css
.budget-page {
  box-sizing: border-box;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 1rem;
  max-width: 1064px; margin: 0 auto;
  padding: 3rem 2rem 4rem;
}
.budget-title { font-family: var(--font-display); font-weight: 400; }
.budget-columns { display: grid; grid-template-columns: minmax(0, 2fr) minmax(0, 1fr); gap: 1rem; }
```

- Put the wide content, such as a table, in the 2fr column and the summary in the 1fr column.
- Use `minmax(0, …)` for columns. A plain `fr` column will not shrink below its content, which can make the page scroll sideways.

## Components
The examples use the prefix `budget-` and sample data names. Swap in your page's prefix and real data. `currency()` stands for the existing Jinja currency macro, so use its real name and import.

### Card
Do not add a shadow. The border alone separates cards from the page.

```css
.budget-card {
  padding: 1.5rem;
  background: var(--paper-card);
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
}
```

### User card
Show a round avatar with the user's initials, then name, email and "Member since" date.

```css
.budget-avatar {
  display: grid; place-items: center; flex-shrink: 0;
  width: 64px; height: 64px; border-radius: 50%;
  background: var(--accent-light);
  color: var(--accent);
}
```

### Stats
Use a `<dl>` of three equal cards, with the label above the value.

```html
<dl class="budget-stats">
  <div class="budget-card">
    <dt class="budget-stat-label">Total spent</dt>
    <dd class="budget-stat-value">{{ currency(stats.total) }}</dd>
  </div>
  <!-- two more cards -->
</dl>
```

```css
.budget-stats {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 1rem; margin: 0;
}
/* Take the small label size from profile.css */
.budget-stat-label { color: var(--ink-muted); }
.budget-stat-value { margin: 0; font-size: 1.75rem; font-weight: 500; }
```

### Table
Keep the ARIA roles. The mobile layout changes the table's `display`, which can remove its built-in table semantics.

```html
<section class="budget-card">
  <h2 id="budget-tx-heading">Transactions</h2>
  <table class="budget-table" role="table" aria-labelledby="budget-tx-heading">
    <thead role="rowgroup">
      <tr role="row">
        <th scope="col" role="columnheader">Date</th>
        <th scope="col" role="columnheader">Description</th>
        <th scope="col" role="columnheader">Category</th>
        <th scope="col" role="columnheader" class="budget-amount">Amount</th>
      </tr>
    </thead>
    <tbody role="rowgroup">
      {% for tx in transactions %}
      <tr role="row">
        <td role="cell" class="budget-date">{{ tx.date }}</td>
        <td role="cell" class="budget-desc">{{ tx.description }}</td>
        <td role="cell" class="budget-cat"><span class="budget-badge cat-food">Food</span></td>
        <td role="cell" class="budget-amount">{{ currency(tx.amount) }}</td>
      </tr>
      {% endfor %}
    </tbody>
  </table>
</section>
```

```css
.budget-table { width: 100%; border-collapse: collapse; }
/* Take the small header size and cell padding from profile.css */
.budget-table th { color: var(--ink-muted); text-align: left; }
.budget-table tbody tr { border-bottom: 1px solid var(--border-soft); }
.budget-desc { overflow-wrap: anywhere; }
.budget-table .budget-amount { text-align: right; font-variant-numeric: tabular-nums; }
```

### Category badge
Classes such as `.cat-food` set `--cat`, which colours both badges and bars. Choose the class from the row's category, as `profile.html` does.

```css
/* Take the pill radius, padding and text size from profile.css */
.budget-badge {
  color: var(--cat);
  background: color-mix(in srgb, var(--cat) 12%, var(--paper-card));
}
```

Check where the `.cat-*` classes are defined. If they are only in `profile.css`, a new page will not load them. Move them to `style.css` instead of copying them, then recheck the profile page.

### Category bar
Use a native `<progress>` element, with the name and amount above it. Its `value` attribute sets the length, so no inline width is needed.

```html
<div class="budget-bar-row cat-food">
  <div class="budget-bar-head">
    <span>Food</span>
    <span>{{ currency(cat.total) }}</span>
  </div>
  <progress class="budget-bar" max="100" value="{{ cat.percent }}"
            aria-label="Food: {{ cat.percent }}% of spending"></progress>
</div>
```

```css
.budget-bar-head { display: flex; justify-content: space-between; gap: 1rem; }
/* Take the track colour and corner radius from profile.css */
.budget-bar { appearance: none; display: block; width: 100%; height: 6px; border: 0; }
.budget-bar::-webkit-progress-value { background: var(--cat); }
.budget-bar::-moz-progress-bar { background: var(--cat); }
```

Keep the last two rules separate. A browser drops a whole combined rule if it does not know one of the selectors.

### Currency
Show amounts as ₹ with a thousands separator and two decimals, such as ₹7,844.50. Always use the existing Jinja macro, so every page formats money the same way.

## Responsive rules
- **900px and below:** stack the two columns.
- **600px and below:** stack the stats, set page padding to `2rem 1rem 3rem`, and show each table row as two lines, with description and amount first, then date and category badge. This keeps amounts on screen.
- **Every width:** the page must never scroll sideways, including at 320px. Fix the cause rather than hiding the overflow, which would cut off content.

Put these rules at the end of the page CSS so they override the base rules:

```css
@media (max-width: 900px) {
  .budget-columns { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 600px) {
  .budget-page { padding: 2rem 1rem 3rem; }
  .budget-stats { grid-template-columns: minmax(0, 1fr); }
  .budget-table, .budget-table tbody { display: block; }
  /* Hidden visually, still read by screen readers */
  .budget-table thead {
    position: absolute; width: 1px; height: 1px;
    overflow: hidden; clip-path: inset(50%); white-space: nowrap;
  }
  .budget-table tbody tr {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    grid-template-areas: "desc amount" "date cat";
  }
  .budget-table .budget-desc { grid-area: desc; }
  .budget-table td.budget-amount { grid-area: amount; }
  .budget-table .budget-date { grid-area: date; }
  .budget-table .budget-cat { grid-area: cat; text-align: right; }
}
```

**Navbar links:** at 600px and below, `style.css` hides navbar links except `.nav-cta` and `.nav-profile`. If you add a link that must stay visible, add an exception for it there, then recheck the navbar at 320px.

## Accessibility
- Use semantic HTML, with one `h1` per page and an `h2` for each section.
- Use real tables with `scope="col"` on column headers, and a `<dl>` for stats.
- When CSS changes a table's `display`, add explicit ARIA table roles. Hide the header visually, not with `display: none`, which also hides it from screen readers.
- Give each `<progress>` an `aria-label`.
- Never convey meaning by colour alone. Always show the category name in badges and beside bars.

## Do not
- Do not use inline styles, `<style>` tags, or CSS or JS frameworks.
- Do not hardcode URLs. Use `url_for()` for every internal link.
- Do not put SQL in routes.
- Do not change the "Sign out" link markup. Tests match it exactly.
- Do not implement stub routes that the task did not ask for.

## Final checklist
- [ ] The template extends `base.html` and loads its own CSS, with prefixed kebab-case classes.
- [ ] Signed-in pages use `@login_required`, and all SQL is in `database/db.py`.
- [ ] Internal links use `url_for()`, and amounts use the currency macro.
- [ ] There are no hex colours, inline styles or `<style>` tags.
- [ ] Headings, tables, stats and progress bars follow the accessibility rules.
- [ ] New tests are in `tests/`, and `pytest` passes.
- [ ] The page matches the profile page and never scrolls sideways at 320, 375, 768 or 1200px.
- [ ] Anything you could not check is reported to the user.