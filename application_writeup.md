<!--
Skeleton for the application report. Rename this file to match whatever
your course calls this deliverable (e.g. IE6700_Project_MilestoneX.md),
fill in the [SCREENSHOT: ...] placeholders with actual screenshots after
running the app, and replace [FILL IN] text with your own words/numbers.
Keep the section structure if it matches your rubric; the content below
follows the same voice as IE6700_Project_Milestone4.pdf (business
problem -> objective -> implementation -> findings -> challenges ->
conclusion), extended with an application layer on top of the MySQL
database from that milestone.
-->

# Husky Bites: Application Layer

**Group 8** &middot; Course IE6700: Data Management for Analytics &middot; Instructor Xuemin Jin

Student 1: Venkata Raja Pratyusha Pillalamarri ([FILL IN email])
Student 2: Mithila Krishna Shashikala ([FILL IN email])

[FILL IN date]

---

## 1. Purpose

Milestone 4 built and validated the `husky_bites` MySQL database: 22 tables, 103,214 rows,
5 views, 6 stored procedures, 24 passing validation checks, and 26 analytical queries. That
milestone answered the proposal's questions *in SQL* &mdash; run a query or call a procedure in
MySQL Workbench and read the result set.

This deliverable puts a real application in front of that same database, so the same
questions can be answered by clicking around a web page instead of writing SQL:

- **For customers:** find outlets that are open right now, nearest first and best-rated,
  with an optional allergy filter (`sp_open_outlets_near`), see a real menu, and place and
  pay for an order (`sp_place_order`, `sp_complete_order`).
- **For vendors:** pick a vendor and a date range and see revenue, supply cost, profit and
  the top-selling items (`sp_vendor_report`).

Every number the app shows is read live from `husky_bites`. The app adds no sample/mock
data of its own; it is a view onto the data already generated and validated in Milestone 4.

## 2. Architecture

```
Browser (Leaflet.js map, Chart.js charts, vanilla JS)
        |  fetch() -> JSON
        v
Flask app (app/app.py)
        |  PyMySQL
        v
MySQL stored procedures / tables (husky_bites)
```

- **Backend:** Python 3.12, Flask. One process, no build step.
- **Database driver:** PyMySQL (pure Python, no C extension to compile).
- **Frontend:** server-rendered HTML templates (Jinja2) plus a small amount of vanilla
  JavaScript per page; Leaflet.js for the map, Chart.js for the vendor revenue chart. No
  frontend framework/build toolchain, which keeps the whole app readable in a handful of
  files for a class project.
- **Write path:** every statement that changes data (`sp_place_order`, `sp_complete_order`,
  `sp_cancel_order`) calls the *existing, unchanged* stored procedure from `procedures.sql`.
  The application layer does not re-implement any business rule (price lookup, promotion
  validation, transaction handling) &mdash; that logic still lives in the database, exactly as
  designed in Milestone 4.
- **Read path:** dropdown lists (customers, vendors) and the vendor dashboard also go
  through the database directly; the map/search endpoint runs a direct `SELECT` with the
  same filters as `sp_open_outlets_near` (open now, active, allergy-safe) but additionally
  returns latitude/longitude and the outlet/schedule IDs, which that procedure does not
  return and the map needs for markers and for opening a menu.

### File manifest (new in this deliverable)

| File | Purpose |
|---|---|
| `app/app.py` | Flask routes: 3 pages, 9 JSON API endpoints |
| `app/db.py` | Database connection helper; a generic `call_procedure()` for stored procedures |
| `app/templates/*.html` | Page templates (home, customer, vendor) |
| `app/static/js/customer.js` | Map, search, menu, cart and checkout logic |
| `app/static/js/vendor.js` | Vendor dashboard logic and chart |
| `app/static/css/style.css` | Styling |

## 3. Customer view: find food, see it on a map, order it

[SCREENSHOT: /customer page with the map loaded, several outlet markers visible]

The map is centered on a configurable search point (default: the same reference point used
as the worked example in `queries.sql` Q1/Q17, 42.3390, -71.0900). Clicking anywhere on the
map, or dragging the blue pin, moves the search point.

[SCREENSHOT: hovering over a marker, showing the outlet's name in a tooltip]

Because the data only exists for 2026-09-01 to 2026-11-13, the date/time field is a
simulated "now" rather than the real clock (the real date is after the data period), bounded
to that window by the input's `min`/`max`.

Searching calls `GET /api/search`, which mirrors `sp_open_outlets_near`'s filters (open at
that date/time, active outlet, and &mdash; if an allergen is chosen &mdash; at least one safe
dish). Results are plotted on the map (colored by food truck vs. fixed store) and listed
nearest-first, then best-rated, matching the procedure's `ORDER BY`.

[SCREENSHOT: menu panel for a selected outlet, real prices and allergens]

[SCREENSHOT: cart with 1-2 items added, subtotal shown]

Clicking an outlet loads its real, currently available menu items (`MenuItem` joined to
`MenuItemIngredient`/`Ingredient` for allergen display). Adding items builds a cart; the
subtotal shown while shopping is a client-side estimate only.

[SCREENSHOT: order placed, showing the order_id and total_amount returned by the database]

Placing the order calls `sp_place_order` with the cart as a JSON list of `{item_id,
quantity}`. **The total shown is the value MySQL computed** (`SalesOrder.total_amount`,
set by the procedure from `OrderItem.line_total` and the promotion discount), not a number
calculated in JavaScript &mdash; this matters because about 6% of order lines in this dataset
were sold before a price increase (`OrderItem.unit_price` is deliberately independent of
today's `MenuItem.price`), so only the database knows the correct historical price.

[SCREENSHOT: completed payment receipt with a real transaction_ref]

Completing payment calls `sp_complete_order`, which enforces the cash/card rule (no card
brand for cash, a card brand required otherwise) and writes the real `Payment` row.

## 4. Vendor view: is this vendor making money?

[SCREENSHOT: vendor dashboard with summary stats, a bar chart of revenue by outlet, and the
top-5-items table, for a real vendor and the full data period]

Picking a vendor and a date range and clicking **Run report** calls `sp_vendor_report`
exactly as written in `procedures.sql`, which returns three result sets: a summary (revenue,
supply cost, profit, margin), revenue by outlet, and the top 5 menu items by revenue for
that vendor and period. [FILL IN: name the vendor you tested and note whether it matched
the profit/loss figure you found in Q5/`v_vendor_performance` during Milestone 4.]

## 5. Design decisions worth explaining in the report

| Decision | Why |
|---|---|
| Direct `SELECT` for the map, instead of changing `sp_open_outlets_near` | The procedure is a submitted Milestone 4 artifact; its result set was designed for a text report, not a map, and didn't need coordinates. Rather than changing it (and the addendum/tests built around it), the app adds its own read query with the same filter logic. |
| All writes go through existing stored procedures | Keeps business-rule enforcement (SIGNAL errors, transactions, the 1:1 Payment rule) in exactly one place: the database. The application never computes a price or a total itself. |
| Simulated "now" instead of the real clock | The data period (2026-09-01 to 2026-11-13) ends before today's real date, so a real-time clock would make every search return nothing. |
| "Who am I" is a dropdown of real customers, not a login system | No authentication was in scope; picking from real `Customer` rows (rather than inventing a fake login) keeps the demo honest about using only real data. |
| PyMySQL over `mysql-connector-python` | Pure Python, no compiled extension, fewer environment surprises on macOS. |

## 6. Testing

[FILL IN: a short table like Milestone 4's, e.g.]

| Test | What was done | Result |
|---|---|---|
| Map search | Searched at the default point/time | [FILL IN: N outlets returned, matches manual `CALL sp_open_outlets_near(...)` in Workbench] |
| Allergen filter | Searched with `peanut` selected | [FILL IN] |
| Place + complete + cancel order | Ordered 2 items, paid by card, then cancelled | [FILL IN: order_id, confirmed status became 'cancelled' and payment 'refunded' via a SELECT] |
| Vendor report | Ran for vendor [FILL IN] over the full period | [FILL IN: matches the numbers in `v_vendor_performance`] |

## 7. Challenges and lessons

[FILL IN &mdash; add any problems hit while building/running this to `challenges_log.md`,
same format as the existing 11 entries (problem, cause, solution, lesson).]

## 8. Conclusion and next steps

The application layer shows the Milestone 4 database answering its own design questions
interactively rather than through hand-run SQL: a map-based search for customers, and a
profit dashboard for vendors, both backed entirely by real data and by the same stored
procedures validated in Milestone 4.

Next, this same `husky_bites` data will be exported into MongoDB and Neo4j so all three
databases hold identical customers, outlets and orders (see `logical_model_addendum.md`'s
notes and Milestone 4's conclusion). A natural extension of this application is a settings
toggle or a side-by-side view letting it query any of the three backends for the same
question &mdash; for example, "outlets my friends love that I haven't tried" (Q21 in SQL)
becomes a short graph pattern in Neo4j, which this Flask app could eventually call instead
of, or alongside, the MySQL path used today.

## Appendix: how to run

```bash
cd husky_bites/app
python3 app.py
# open http://127.0.0.1:5050
```

Requires `husky_bites` already loaded in MySQL per the main `README.md` run order
(schema.sql, data.sql, views.sql, procedures.sql at minimum).
