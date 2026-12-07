<!--
Initial draft of Milestone 5. Placeholders:
  [SCREENSHOT: ...]  replace with a screenshot from the running app
  [FILL IN]          replace with your own text or value
Every number below was read from the running app or the husky_bites
database on 29 November 2026. Rebuild the database (schema.sql, data.sql,
views.sql, procedures.sql) before taking final screenshots: the live
database currently holds 2 cancelled test orders (see section 8).
-->

<div align="center">

[Northeastern University seal]

# Project Title: Husky Bites

## Project Milestone 5: Application in Python

**Group 8**

**Course IE6700: Data Management for Analytics**
**Course Instructor: Xuemin Jin**

**Student 1:** Venkata Raja Pratyusha Pillalamarri (pillalamarri.v@northeastern.edu)

**Student 2:** Mithila Krishna Shashikala (krishnashashikala.m@northeastern.edu)

29th November, 2026

</div>

**Percentage of effort contributed by Student 1:** [FILL IN]%
**Percentage of effort contributed by Student 2:** [FILL IN]%

**Signature of student 1:** [FILL IN]
**Signature of student 2:** [FILL IN]

---

## 1 Business Problem

Campus food information is scattered and changes daily. Trucks move between locations, hours
shift, and menus and prices are posted nowhere central. Customers walk to an outlet that is closed,
and vendors have no view of which locations, times and dishes sell or whether they make a profit.

Milestone 4 built the database that connects this information. This milestone puts an application
in front of it, so customers and vendors can get answers from a web page instead of from SQL.

## 2 Objective

The application covers both groups named in the proposal. Each feature uses a database object
built and tested in Milestone 4, or a query with the same logic.

| User | Question | Page | Database object used |
|---|---|---|---|
| Customer | Which outlets are open now, nearest first, best rated? | Find Food (map and list) | Same logic as `sp_open_outlets_near` / Q1 |
| Customer | Which dishes avoid my allergy? | Find Food (allergy filter, menu) | `MenuItemIngredient`, `Ingredient.allergen` |
| Customer | Which outlets do my friends like that I have not tried? | Find Food (recommendations) | Same logic as Q21 |
| Customer | Place and pay for an order | Find Food (cart) | `sp_place_order`, `sp_complete_order`, `sp_cancel_order` |
| Vendor | Revenue, supply cost, profit and margin for a period | Vendor Dashboard | `sp_vendor_report` |
| Vendor | Which outlets and cuisines bring orders? | Vendor Dashboard | Same logic as `sp_vendor_report` result set 2, plus `Cuisine` |
| Vendor | What do customers say, and which dishes earn the most per sale? | Vendor Dashboard | `Review`, `Outlet.avg_rating`, same logic as `v_menu_item_profile` |

## 3 Starting Point: the Milestone 4 Database

The application runs on the database delivered in Milestone 4, unchanged:

| Item | Count |
|---|---|
| Tables | 22 (12 from the logical model, 10 from the extension) |
| Rows loaded | 103,214 |
| Validation checks returning 0 violations | 24 of 24 |
| Views | 5 |
| Stored procedures | 6 (all 7 invalid test calls rejected) |
| Analytical queries | 26 (Q0 to Q25) |
| Data period | 2026-09-01 to 2026-11-13 |

No table, view or procedure was changed for this milestone, so `logical_model_addendum.md` needs no
update.

## 4 Application Design

### 4.1 Technology

| Part | Choice | Reason |
|---|---|---|
| Web server | Python 3.12, Flask 3.1.3 | Small framework; one file of routes |
| Database driver | PyMySQL 2.2.8 | Pure Python, nothing to compile on macOS |
| Map | Leaflet 1.9.4 with OpenStreetMap tiles | Free, no account or API key |
| Charts | Chart.js 4.4.4 | Bar charts on the vendor page |
| Pages | HTML templates (Jinja2) and plain JavaScript | No build step |

```
Browser (HTML, JavaScript, Leaflet map, Chart.js)
        |  HTTP requests, JSON responses
        v
Flask application (app/app.py, app/db.py)
        |  SQL and CALL statements through PyMySQL
        v
MySQL 8 database husky_bites (tables, views, stored procedures)
```

### 4.2 Files

The application is 1,421 lines in 9 files, all in the `app/` folder:

| File | Lines | Contents |
|---|---|---|
| `app.py` | 455 | 12 routes: 3 pages and 9 JSON endpoints |
| `db.py` | 91 | Connection helper; `call_procedure()` for stored procedures with result sets and OUT parameters |
| `templates/` (4 files) | 225 | Base layout, home, customer and vendor pages |
| `static/js/customer.js` | 401 | Map, search, recommendations, menu, cart and checkout |
| `static/js/vendor.js` | 109 | Vendor dashboard tables and charts |
| `static/css/style.css` | 140 | Layout and colors |

### 4.3 Endpoints

| Endpoint | Method | What it does | Writes data? |
|---|---|---|---|
| `/api/search` | GET | Open outlets near a point at a date and time, with an optional allergen | No |
| `/api/outlets/<id>/menu` | GET | Available menu items with price, vegetarian flag and allergens | No |
| `/api/customers/lookup` | GET | Finds one customer by ID or exact full name | No |
| `/api/customers/<id>/recommendations` | GET | Outlets the customer's friends favorited that the customer never ordered from | No |
| `/api/orders` | POST | Calls `sp_place_order` | Yes |
| `/api/orders/<id>/complete` | POST | Calls `sp_complete_order` | Yes |
| `/api/orders/<id>/cancel` | POST | Calls `sp_cancel_order` | Yes |
| `/api/vendors` | GET | Active vendors for the dropdown | No |
| `/api/vendor-report` | GET | Calls `sp_vendor_report`, plus cuisine, rating, review and item-margin queries | No |

All 3 endpoints that write data call an existing stored procedure. The application does not
compute prices, totals or payment rules itself; those stay in the database, where Milestone 4 tested
them.

## 5 Customer View

### 5.1 Map and search

[SCREENSHOT: Find Food page after a search, map with truck and store icons and the results list]

The customer picks a point on the map (click, or drag the pin), a date and time, and an optional
allergy. The search returns outlets that are open at that time, sorted by distance and then by
rating, the same order as `sp_open_outlets_near`.

The data ends on 2026-11-13, before today's date, so the page uses the date and time field as
"now" instead of the computer clock. The field only accepts dates inside the data period.

Results at the default point (42.3390, -71.0900):

| Date and time | Outlets open | Food trucks | Fixed stores | Nearest |
|---|---|---|---|---|
| 2026-11-12 12:30 | 36 | 31 | 5 | Urban Bites Truck 2, 47 m (farthest 486 m) |
| 2026-11-12 19:30 | 20 | 15 | 5 | [FILL IN from screenshot] |

The 12:30 result matches the Q1 output in Milestone 4: Urban Bites Truck 2 at 47 m, then Big
Express Truck 2 and Rolling Bistro Truck at 181 m.

### 5.2 Map markers and hover details

[SCREENSHOT: hover tooltip over a food truck]

Food trucks show a truck icon on a blue badge and fixed stores a storefront icon on an orange badge,
with a legend in the corner. Hovering over a marker shows:

- outlet name and type
- cuisine and opening hours for that slot (for example 11:00 to 14:30)
- average rating
- an estimate of how busy the outlet is (section 5.6)

A map style control offers Day, Night and Auto. Auto switches to Night for times from 19:00 to
05:59, based on the chosen date and time.

[SCREENSHOT: same search in Night style, for example at 19:30]

### 5.3 Allergy filter

[SCREENSHOT: menu panel showing allergens and the vegetarian tag]

An outlet stays in the results if it has at least one available dish without the chosen allergen,
the same rule as `sp_open_outlets_near`. At 2026-11-12 12:30 no outlet dropped out for any of the 9
allergens: every open outlet had at least one safe dish. The filter does change the number of safe
dishes across the 36 outlets:

| Allergen | Outlets returned | Safe dishes across those outlets |
|---|---|---|
| none | 36 | 256 |
| gluten | 36 | 169 |
| dairy | 36 | 168 |

The menu panel lists each dish's allergens, so the customer can see which dishes are safe.

### 5.4 Placing an order

[SCREENSHOT: cart with items, then the confirmation with order number and total]

[SCREENSHOT: payment receipt with the transaction reference]

The customer adds items to a cart and places the order. The total shown afterwards is the
`total_amount` that `sp_place_order` stored, not a number calculated in the browser. This matters
because `OrderItem.unit_price` keeps the price at order time, so only the database holds the correct
amount.

Test order (customer 2004, Urban Bites Truck 2, 2026-11-12 12:30, cash):

| Step | Procedure | Result |
|---|---|---|
| Place 1 Knafeh ($5.50) and 2 Soda ($2.50) | `sp_place_order` | Order 20004, status placed, total $10.50 |
| Pay with a $1.50 tip | `sp_complete_order` | Payment 19270, amount $10.50, card brand NULL (cash), reference TXN00020004 |
| Cancel | `sp_cancel_order` | Order status cancelled, payment status refunded, both rows kept |

The procedures' error messages reach the page. For example, an order outside the slot's hours
returns "Order time is outside the schedule slot". [FILL IN: screenshot of one rejected order]

### 5.5 Customer identity and privacy

The first version filled a dropdown with all 2,500 customers' names, IDs and departments, which any
visitor could read. It was replaced by a lookup that returns one customer only:

| Input | Result |
|---|---|
| `2004` | Aarav Ali (id 2004) |
| `Aarav Lopez` | Refused: two customers have this name, so the page asks for the ID |
| `999999` | Refused: no customer found |
| Old endpoint `/api/customers` | Removed (returns 404) |

Searching the map needs no identity. The ID is only needed for recommendations and orders.

### 5.6 Busy estimate

The database has no live queue data, so the application estimates how busy an outlet is from orders
already placed in the slot:

- **Food trucks** have a capacity column, `FoodTruck.max_orders_per_hour` (8 to 20, average 15.1).
  Orders placed or completed in the slot are divided by capacity × slot length in hours. Below 40% is
  Quiet, 40% to 75% Moderate, above 75% Busy.
- **Fixed stores** have no capacity column, so they show the order count only, with no label.

Applied to every food truck slot in the data:

| Truck slots | Quiet | Moderate | Busy | Most orders in one slot | Highest ratio |
|---|---|---|---|---|---|
| 2,497 | 2,491 | 6 | 0 | 32 | 0.49 |

The generated orders stay well below the trucks' stated capacity, so the label is almost always
Quiet. The order count shown next to it is more informative for comparing outlets. [FILL IN: keep
the thresholds, or set them relative to other slots (for example the busiest third), and give the
reason]

### 5.7 Recommendations from friends

[SCREENSHOT: "Recommended by your friends" panel for customer 195]

After the customer enters an ID, the page lists outlets their friends favorited that the customer has
never ordered from. The query is Q21 with the customer as a parameter. For customer 195 (the
Milestone 4 example) it returns 7 outlets. The first is Campus Table Cafe (Chinese, rating 2.84),
favorited by 2 friends.

## 6 Vendor View

[SCREENSHOT: vendor dashboard summary and revenue-by-outlet chart for Big Bowl LLC]

The vendor picks a vendor and a date range. The summary, revenue per outlet and top 5 items come from
`sp_vendor_report`.

Big Bowl LLC (vendor 1), 2026-09-01 to 2026-11-13:

| Completed orders | Revenue | Supply cost | Profit | Margin |
|---|---|---|---|---|
| 394 | $7,151.25 | $4,301.43 | $2,849.82 | 39.9% |

These match Big Bowl LLC's row in `v_vendor_performance` in Milestone 4.

### 6.1 Demand by outlet and cuisine

[SCREENSHOT: demand by cuisine chart and table]

| Outlet | Cuisine | Completed orders | Revenue |
|---|---|---|---|
| Big Bowl Truck 2 | Korean | 240 | $4,509.25 |
| Big Bowl Truck 1 | Indian | 154 | $2,642.00 |

Each of this vendor's outlets serves a different cuisine, so the cuisine chart has the same two bars
as the outlet chart. For a vendor with several outlets of one cuisine, the cuisine chart groups them.

### 6.2 Ratings and customer feedback

[SCREENSHOT: ratings table and recent reviews]

| Outlet | Average rating | Reviews |
|---|---|---|
| Big Bowl Truck 1 | 4.02 | 50 |
| Big Bowl Truck 2 | 2.82 | 61 |

Truck 2 brings 63% of the vendor's revenue ($4,509.25 of $7,151.25) but has the lower rating. The
dashboard also lists the vendor's 20 most recent reviews, for example "The bibimbap was really good.
Big portions. Friendly staff." (4 stars, 2026-11-13).

### 6.3 Menu item profitability

[SCREENSHOT: menu item profitability table]

Food cost per dish is the recipe quantity × ingredient cost, the same calculation as
`v_menu_item_profile`. For Big Bowl LLC's 14 available items:

| Measure | Value |
|---|---|
| Highest gross margin | Korean Fried Chicken, $10.85 on a $13.25 price (food cost 18.1%) |
| Lowest gross margin | Soda, $1.57 on a $2.00 price |
| Food cost % range | 11.5% (Chana Masala) to 39.3% (Kimchi Fried Rice) |
| Items sold below food cost | 0 |

Korean Fried Chicken also leads the vendor's sales (79 units, $1,045.75), so the best-selling dish is
also the one with the highest margin per sale.

## 7 Design Decisions

| Decision | Reason |
|---|---|
| Every write goes through an existing stored procedure | The rules for price, promotion, time slot and payment stay in one place, the database, where Milestone 4 tested them |
| Map search is a separate SQL query, not `sp_open_outlets_near` | The procedure does not return coordinates or schedule IDs, which the map and the order form need. Changing it would change a Milestone 4 deliverable |
| The date and time field acts as "now" | The data ends on 2026-11-13, so the real clock would always find nothing open |
| Customer lookup by ID or exact name, no list | Showing all 2,500 customers would reveal other students' details |
| Busy label for trucks only | Only trucks have a capacity column; a label for stores would need an invented number |
| Night map by inverting OpenStreetMap tiles with CSS | Ready-made dark map tiles (CARTO) now require an API key |
| SVG icons instead of emoji | Emoji look different on each operating system |
| Colors from a tested palette | Blue (#257de0), orange (#f47230) and aqua (#00b894) were checked for color-blind readability: smallest color-blind difference ΔE 12.6 (target 8 or more). Each color always has a text label or icon next to it |

## 8 Testing

| Test | Result |
|---|---|
| All 12 routes respond | Pass |
| Search at the default point and time | 36 outlets, nearest 47 m, matches Milestone 4 Q1 |
| Allergy filter | Safe dishes fall from 256 to 169 (gluten); outlet count unchanged at 36 |
| Place, pay, cancel an order | Total $10.50 from the database; payment refunded on cancel; no rows deleted |
| Customer lookup | ID found; duplicate name and unknown ID refused; full list endpoint removed |
| Recommendations for customer 195 | 7 outlets, same logic as Q21 |
| Vendor report for vendor 1 | Matches `v_vendor_performance` from Milestone 4 |
| Item profitability for vendor 1 | 14 items, none below food cost |
| Browser check (map icons, tooltip, Night style) | Rendered correctly; the only console error was a missing favicon |

**State of the database after testing.** The live database holds 20,002 orders. Orders 20003 and
20004 are identical cancelled test orders (customer 2004, $10.50, payment refunded). They break no
validation rule, but they change the counts reported in Milestone 4. Following the project rule of
never fixing data by hand, the database will be rebuilt from `schema.sql`, `data.sql`, `views.sql`
and `procedures.sql` before the final screenshots. [FILL IN: confirm validation.sql still returns 0
for all 24 checks after the rebuild]

## 9 Challenges and Lessons

| Problem | Cause | Solution | Lesson |
|---|---|---|---|
| Every search would find nothing open | The data ends on 2026-11-13; the real date is later | The date and time field acts as "now", limited to the data period | A demo has to respect the data period |
| The map needed coordinates the procedure does not return | `sp_open_outlets_near` was designed for a text result | A separate query with the same filters plus coordinates and IDs | Check a procedure's output columns before building on it |
| All 2,500 customers' names visible in a dropdown | The first design loaded the whole Customer table into the page | Lookup that returns one customer; old endpoint removed | Data sent to the browser is public |
| "Address already in use" on port 5050 | The server was already running in another terminal; Flask's reloader shows 2 processes | Used the running server | Check what holds a port before starting a second copy |
| Map showed "API KEY REQUIRED" | CARTO's tiles now need an API key | Night style made by inverting OpenStreetMap tiles with CSS | Free services change their terms; prefer options that need no account |
| Vegetarian tag had the fixed-store color | The tag reused the store's CSS class | Separate class for the tag | One class per meaning |
| Busy label almost always Quiet | Generated orders stay below truck capacity (highest ratio 0.49) | Order count shown next to the label | Check an indicator against the whole data set, not one example |
| Order count 20,002 instead of 20,000 | Test orders placed during testing | Rebuild from the scripts | Testing writes on the real database change reported figures |

These entries will also be added to `challenges_log.md`. [FILL IN]

## 10 Conclusion and Next Steps

The application answers the proposal's questions from a browser: 12 routes over the unchanged
Milestone 4 database, with all writes going through the existing stored procedures. Its figures
match the Milestone 4 queries where they overlap (Q1 search order, vendor profit from
`v_vendor_performance`, recommendations from Q21).

Next steps:

1. Rebuild the database and take the final screenshots for this report.
2. Decide how the busy estimate should be set (section 5.6).
3. Export the same data to **MongoDB**: orders with their lines and payment embedded, and outlets
   with their menu and reviews.
4. Export the same data to **Neo4j**: customers, outlets and dishes as nodes; friendships,
   favorites, orders and reviews as relationships. Review text names the dish ordered, so a review
   can be linked to its dish, and Q21 becomes a short graph pattern.
5. Compare how MySQL, MongoDB and Neo4j answer the same questions.

## Appendix: How to Run

Requirements: the `husky_bites` database loaded as described in `README.md` (`schema.sql`,
`data.sql`, `views.sql`, `procedures.sql`), and Python 3 with Flask and PyMySQL.

```
cd husky_bites/app
python3 -m pip install -r requirements.txt
python3 app.py
```

Open `http://127.0.0.1:5050`. Database settings can be changed with the environment variables
`DB_HOST`, `DB_USER`, `DB_PASSWORD`, `DB_NAME` and `DB_PORT` (defaults: 127.0.0.1, root, no
password, husky_bites, 3306).
