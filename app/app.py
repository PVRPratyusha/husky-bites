"""
Husky Bites application - Flask backend.

Two views, matching the two personas from the project proposal:
  /customer   find outlets open now, nearest first, allergy-safe,
              browse a real menu, and place + pay for a demo order.
  /vendor     the vendor dashboard (sp_vendor_report): revenue, supply
              cost, profit, and top-selling items for a date range.

Design rule followed throughout: every statement that WRITES to the
database (placing an order, completing it, cancelling it) calls one of
the stored procedures in procedures.sql unchanged, so the business rules
those procedures enforce (SIGNAL on bad input, transactions, etc.) are
never duplicated or bypassed in Python. Only read-only display queries
(the map search, the menu listing, the dropdown lists) are written here
directly, because they need a shape the procedures don't return (e.g.
sp_open_outlets_near doesn't return latitude/longitude, which the map
needs for markers).

All data shown comes from the husky_bites MySQL database. Nothing in
this file is hard-coded sample data.
"""

import json
from datetime import date, datetime, timedelta
from decimal import Decimal

import pymysql
from flask import Flask, jsonify, render_template, request

import db

app = Flask(__name__)

# The generator only built data for this window (see CLAUDE.md / README).
# The app's "now" is simulated and must fall inside it, or every search
# returns nothing.
DATA_PERIOD_START = "2026-09-01"
DATA_PERIOD_END = "2026-12-10"
DEFAULT_WHEN = "2026-11-12T12:30"          # matches queries.sql Q1/Q17
DEFAULT_LAT = 42.3390
DEFAULT_LON = -71.0900

ALLERGENS = ["dairy", "egg", "gluten", "peanut", "tree nut", "soy", "sesame", "fish", "shellfish"]


# ---------------------------------------------------------------------
# JSON helper: PyMySQL hands back Decimal (money), date/datetime, and
# timedelta (MySQL TIME columns come back as timedelta in Python, not
# a clock time) - none of these are JSON-serializable by default.
# ---------------------------------------------------------------------
def to_jsonable(value):
    if isinstance(value, list):
        return [to_jsonable(v) for v in value]
    if isinstance(value, dict):
        return {k: to_jsonable(v) for k, v in value.items()}
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, timedelta):
        total_minutes = int(value.total_seconds() // 60)
        return f"{total_minutes // 60:02d}:{total_minutes % 60:02d}"
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def api_error(message, status=400):
    return jsonify({"error": message}), status


# ---------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------
@app.route("/")
def home():
    return render_template(
        "home.html",
        data_start=DATA_PERIOD_START,
        data_end=DATA_PERIOD_END,
    )


@app.route("/customer")
def customer_page():
    return render_template(
        "customer.html",
        data_start=DATA_PERIOD_START,
        data_end=DATA_PERIOD_END,
        default_when=DEFAULT_WHEN,
        default_lat=DEFAULT_LAT,
        default_lon=DEFAULT_LON,
        allergens=ALLERGENS,
    )


@app.route("/vendor")
def vendor_page():
    return render_template(
        "vendor.html",
        data_start=DATA_PERIOD_START,
        data_end=DATA_PERIOD_END,
    )


# ---------------------------------------------------------------------
# Reference data (for dropdowns) - real rows only
# ---------------------------------------------------------------------
@app.route("/api/customers/lookup")
def api_customer_lookup():
    """
    Resolve one customer by ID or exact full name, and nothing more -
    never lists other customers. This is looked up only at checkout
    time, not while browsing, so browsing the map stays anonymous.
    """
    q = (request.args.get("q") or "").strip()
    if not q:
        return api_error("Enter your customer ID or your full name")

    if q.isdigit():
        rows = db.query(
            "SELECT customer_id, name FROM Customer WHERE customer_id = %s", (int(q),)
        )
    else:
        rows = db.query("SELECT customer_id, name FROM Customer WHERE name = %s", (q,))

    if not rows:
        return api_error("No customer found. Check your ID, or type your full name exactly.", 404)
    if len(rows) > 1:
        return api_error("More than one customer has that name - enter your customer ID instead.", 409)
    return jsonify(to_jsonable(rows[0]))


@app.route("/api/vendors")
def api_vendors():
    rows = db.query(
        """
        SELECT vendor_id, business_name
        FROM Vendor
        WHERE status = 'active'
        ORDER BY business_name
        """
    )
    return jsonify(to_jsonable(rows))


# ---------------------------------------------------------------------
# Customer: map + search
#
# This mirrors sp_open_outlets_near (same filters: open at p_when, active,
# allergen-safe, nearest first then best rated) but also selects
# outlet_id, schedule_id and the location's latitude/longitude, which the
# stored procedure does not return and the map needs for markers.
# ---------------------------------------------------------------------
SEARCH_SQL = """
SELECT o.outlet_id, s.schedule_id, o.name AS outlet, c.name AS cuisine,
       o.outlet_type, o.avg_rating,
       l.name AS location, l.latitude, l.longitude,
       s.start_time, s.end_time,
       ft.max_orders_per_hour,
       (SELECT COUNT(*) FROM SalesOrder so2
         WHERE so2.schedule_id = s.schedule_id
           AND so2.status IN ('placed', 'completed'))          AS orders_in_slot,
       ROUND(ST_Distance_Sphere(POINT(l.longitude, l.latitude),
                                 POINT(%s, %s))) AS distance_m,
       (SELECT COUNT(*)
          FROM MenuItem m
         WHERE m.outlet_id = o.outlet_id
           AND m.is_available = TRUE
           AND (%s IS NULL OR NOT EXISTS (
                 SELECT 1
                   FROM MenuItemIngredient mi
                   JOIN Ingredient i ON i.ingredient_id = mi.ingredient_id
                  WHERE mi.item_id = m.item_id AND i.allergen = %s))
       ) AS safe_dishes
FROM Schedule s
JOIN Outlet   o ON o.outlet_id   = s.outlet_id
JOIN Cuisine  c ON c.cuisine_id  = o.cuisine_id
JOIN Location l ON l.location_id = s.location_id
LEFT JOIN FoodTruck ft ON ft.outlet_id = o.outlet_id
WHERE s.service_date = DATE(%s)
  AND TIME(%s) BETWEEN s.start_time AND s.end_time
  AND o.active_status = 'active'
HAVING safe_dishes > 0
ORDER BY distance_m, o.avg_rating DESC
"""


def add_demand_level(rows):
    """
    Estimate how busy each result is from real data, not a live sensor:
    food trucks have a real max_orders_per_hour capacity column, so
    orders already placed in this slot vs. that capacity (scaled to the
    slot's length) gives a genuine Quiet/Moderate/Busy estimate. Fixed
    stores have no equivalent throughput column in the schema, so rather
    than invent a conversion constant, they only get the real order
    count - no fabricated label.
    """
    for row in rows:
        capacity_per_hour = row.pop("max_orders_per_hour")
        if capacity_per_hour:
            slot_hours = (row["end_time"] - row["start_time"]).total_seconds() / 3600
            capacity = capacity_per_hour * slot_hours
            ratio = row["orders_in_slot"] / capacity if capacity > 0 else 0
            row["demand_level"] = "Quiet" if ratio < 0.4 else "Moderate" if ratio < 0.75 else "Busy"
        else:
            row["demand_level"] = None
    return rows


@app.route("/api/search")
def api_search():
    try:
        lat = float(request.args["lat"])
        lon = float(request.args["lon"])
        when = request.args["when"]
    except (KeyError, ValueError):
        return api_error("lat, lon and when are required")

    allergen = request.args.get("allergen") or None
    when = when.replace("T", " ") + (":00" if len(when) == 16 else "")

    rows = db.query(SEARCH_SQL, (lon, lat, allergen, allergen, when, when))
    rows = add_demand_level(rows)
    return jsonify(to_jsonable(rows))


# Same logic as queries.sql Q21 ("outlets my friends favorited that I have
# never ordered from"), parameterized by customer instead of the fixed
# @customer = 195 example.
RECOMMENDATIONS_SQL = """
WITH my_friends AS (
    SELECT customer_id_2 AS friend_id FROM Friendship WHERE customer_id_1 = %s
    UNION
    SELECT customer_id_1 FROM Friendship WHERE customer_id_2 = %s
)
SELECT o.outlet_id, o.name AS outlet, c.name AS cuisine, o.avg_rating,
       COUNT(*) AS friends_who_favorite,
       GROUP_CONCAT(cu.name ORDER BY cu.name SEPARATOR ', ') AS friends
FROM my_friends f
JOIN FavoriteOutlet fo ON fo.customer_id = f.friend_id
JOIN Customer       cu ON cu.customer_id = f.friend_id
JOIN Outlet         o  ON o.outlet_id    = fo.outlet_id
JOIN Cuisine        c  ON c.cuisine_id   = o.cuisine_id
WHERE o.active_status = 'active'
  AND NOT EXISTS (SELECT 1
                  FROM SalesOrder so
                  JOIN Schedule s ON s.schedule_id = so.schedule_id
                  WHERE so.customer_id = %s AND s.outlet_id = o.outlet_id)
GROUP BY o.outlet_id, o.name, c.name, o.avg_rating
ORDER BY friends_who_favorite DESC, o.avg_rating DESC
LIMIT 10
"""


@app.route("/api/customers/<int:customer_id>/recommendations")
def api_customer_recommendations(customer_id):
    rows = db.query(RECOMMENDATIONS_SQL, (customer_id, customer_id, customer_id))
    return jsonify(to_jsonable(rows))


@app.route("/api/outlets/<int:outlet_id>/menu")
def api_outlet_menu(outlet_id):
    rows = db.query(
        """
        SELECT m.item_id, m.item_name, m.category, m.price, m.is_vegetarian,
               COALESCE(GROUP_CONCAT(DISTINCT i.allergen SEPARATOR ', '), 'none') AS allergens
        FROM MenuItem m
        LEFT JOIN MenuItemIngredient mi ON mi.item_id = m.item_id
        LEFT JOIN Ingredient i ON i.ingredient_id = mi.ingredient_id AND i.allergen IS NOT NULL
        WHERE m.outlet_id = %s AND m.is_available = TRUE
        GROUP BY m.item_id, m.item_name, m.category, m.price, m.is_vegetarian
        ORDER BY m.category, m.item_name
        """,
        (outlet_id,),
    )
    return jsonify(to_jsonable(rows))


# ---------------------------------------------------------------------
# Customer: place, complete and cancel a real order via the stored
# procedures in procedures.sql. No order logic is re-implemented here.
# ---------------------------------------------------------------------
@app.route("/api/orders", methods=["POST"])
def api_place_order():
    body = request.get_json(force=True)
    items = body.get("items") or []
    when = body["order_datetime"].replace("T", " ")
    when = when + (":00" if len(when) == 16 else "")

    args = [
        body["customer_id"],
        body["schedule_id"],
        when,
        body["payment_method"],
        json.dumps(items),
        body.get("promo_code") or None,
        0,  # placeholder for the OUT parameter p_order_id
    ]

    try:
        _, outs = db.call_procedure("sp_place_order", args, result_sets=0, out_params=1)
    except pymysql.MySQLError as e:
        return api_error(e.args[1] if len(e.args) > 1 else str(e))

    order_id = outs[0]
    row = db.query(
        "SELECT order_id, status, total_amount FROM SalesOrder WHERE order_id = %s",
        (order_id,),
    )[0]
    return jsonify(to_jsonable(row))


# ---------------------------------------------------------------------
# Order tracking (read-only). The database stores only three order states
# (placed, completed, cancelled), so "Preparing" and "Ready" are not stored:
# the app estimates the ready time from the number of items and the orders
# still waiting ahead of this one at the same outlet slot. Nothing is
# written; the status itself always comes from MySQL.
# ---------------------------------------------------------------------
ORDER_TRACK_SQL = """
SELECT so.order_id, so.status, so.order_datetime, so.payment_method, so.total_amount,
       o.name AS outlet, o.outlet_type, s.service_date, s.start_time, s.end_time,
       c.name AS customer,
       (SELECT COALESCE(SUM(oi.quantity), 0) FROM OrderItem oi
         WHERE oi.order_id = so.order_id) AS units,
       (SELECT COUNT(*) FROM SalesOrder q
         WHERE q.schedule_id = so.schedule_id AND q.status = 'placed'
           AND q.order_id < so.order_id) AS orders_ahead
FROM SalesOrder so
JOIN Schedule s ON s.schedule_id = so.schedule_id
JOIN Outlet   o ON o.outlet_id   = s.outlet_id
JOIN Customer c ON c.customer_id = so.customer_id
WHERE so.order_id = %s
"""

ORDER_LINES_SQL = """
SELECT oi.line_nr, m.item_name, oi.quantity, oi.unit_price, oi.line_total
FROM OrderItem oi
JOIN MenuItem m ON m.item_id = oi.item_id
WHERE oi.order_id = %s
ORDER BY oi.line_nr
"""

ORDER_PAYMENT_SQL = """
SELECT amount, tip_amount, card_brand, transaction_ref, paid_at, payment_status
FROM Payment WHERE order_id = %s
"""


@app.route("/api/orders/<int:order_id>")
def api_track_order(order_id):
    rows = db.query(ORDER_TRACK_SQL, (order_id,))
    if not rows:
        return api_error(f"Order #{order_id} does not exist.", 404)
    order = dict(rows[0])
    units = int(order["units"])
    ahead = int(order["orders_ahead"]) if order["status"] == "placed" else 0
    # Estimate: 5 min base + 2 min per item + 3 min per order waiting ahead, at most 45 min.
    prep_minutes = min(5 + 2 * units + 3 * ahead, 45)
    order["orders_ahead"] = ahead
    order["prep_minutes"] = prep_minutes
    order["est_ready_at"] = order["order_datetime"] + timedelta(minutes=prep_minutes)
    order["lines"] = db.query(ORDER_LINES_SQL, (order_id,))
    payment = db.query(ORDER_PAYMENT_SQL, (order_id,))
    order["payment"] = payment[0] if payment else None
    return jsonify(to_jsonable(order))


@app.route("/api/orders/<int:order_id>/complete", methods=["POST"])
def api_complete_order(order_id):
    body = request.get_json(force=True)
    args = [order_id, body.get("card_brand") or None, body.get("tip", 0)]

    try:
        db.call_procedure("sp_complete_order", args, result_sets=0, out_params=0)
    except pymysql.MySQLError as e:
        return api_error(e.args[1] if len(e.args) > 1 else str(e))

    row = db.query(
        """
        SELECT payment_id, order_id, amount, tip_amount, card_brand,
               transaction_ref, paid_at, payment_status
        FROM Payment WHERE order_id = %s
        """,
        (order_id,),
    )[0]
    return jsonify(to_jsonable(row))


@app.route("/api/orders/<int:order_id>/cancel", methods=["POST"])
def api_cancel_order(order_id):
    try:
        db.call_procedure("sp_cancel_order", [order_id], result_sets=0, out_params=0)
    except pymysql.MySQLError as e:
        return api_error(e.args[1] if len(e.args) > 1 else str(e))
    return jsonify({"order_id": order_id, "status": "cancelled"})


# ---------------------------------------------------------------------
# Vendor dashboard: sp_vendor_report returns the authoritative summary,
# per-outlet revenue and top items (profit/margin logic stays in the
# database, unchanged). The cuisine breakdown and ratings/reviews below
# are read-only enrichments, written here the same way the map query is:
# the per-outlet query mirrors sp_vendor_report's own "revenue per
# outlet" result set exactly, with a Cuisine join added.
# ---------------------------------------------------------------------
VENDOR_OUTLET_SQL = """
SELECT o.outlet_id, o.name AS outlet, o.outlet_type, c.name AS cuisine,
       COUNT(so.order_id)                AS completed_orders,
       COALESCE(SUM(so.total_amount), 0) AS revenue
FROM Outlet o
JOIN Cuisine c ON c.cuisine_id = o.cuisine_id
LEFT JOIN Schedule s
       ON s.outlet_id = o.outlet_id
      AND s.service_date BETWEEN %s AND %s
LEFT JOIN SalesOrder so
       ON so.schedule_id = s.schedule_id
      AND so.status = 'completed'
WHERE o.vendor_id = %s
GROUP BY o.outlet_id, o.name, o.outlet_type, c.name
ORDER BY revenue DESC
"""

VENDOR_CUISINE_SQL = """
SELECT c.name AS cuisine,
       COUNT(so.order_id)                AS completed_orders,
       COALESCE(SUM(so.total_amount), 0) AS revenue
FROM Outlet o
JOIN Cuisine c ON c.cuisine_id = o.cuisine_id
LEFT JOIN Schedule s
       ON s.outlet_id = o.outlet_id
      AND s.service_date BETWEEN %s AND %s
LEFT JOIN SalesOrder so
       ON so.schedule_id = s.schedule_id
      AND so.status = 'completed'
WHERE o.vendor_id = %s
GROUP BY c.name
ORDER BY revenue DESC
"""

# How customers pay at this vendor's outlets in the period (pie chart):
# completed orders and revenue per payment method (cash, card, mobile).
VENDOR_PAYMENT_SQL = """
SELECT so.payment_method,
       COUNT(*)             AS completed_orders,
       SUM(so.total_amount) AS revenue
FROM SalesOrder so
JOIN Schedule s ON s.schedule_id = so.schedule_id
JOIN Outlet   o ON o.outlet_id   = s.outlet_id
WHERE so.status = 'completed'
  AND s.service_date BETWEEN %s AND %s
  AND o.vendor_id = %s
GROUP BY so.payment_method
ORDER BY completed_orders DESC
"""

VENDOR_RATINGS_SQL = """
SELECT o.outlet_id, o.name AS outlet, o.avg_rating,
       (SELECT COUNT(*) FROM Review r WHERE r.outlet_id = o.outlet_id) AS review_count
FROM Outlet o
WHERE o.vendor_id = %s
ORDER BY o.avg_rating IS NULL, o.avg_rating DESC
"""

VENDOR_ITEM_PROFIT_SQL = """
SELECT m.item_id, m.item_name, o.name AS outlet, m.category, m.price,
       ROUND(SUM(mi.quantity_per_serving * i.cost_per_unit), 2)           AS food_cost,
       ROUND(m.price - SUM(mi.quantity_per_serving * i.cost_per_unit), 2) AS gross_margin,
       ROUND(100 * SUM(mi.quantity_per_serving * i.cost_per_unit) / m.price, 1) AS food_cost_pct
FROM MenuItem m
JOIN Outlet             o  ON o.outlet_id     = m.outlet_id
JOIN MenuItemIngredient mi ON mi.item_id      = m.item_id
JOIN Ingredient         i  ON i.ingredient_id = mi.ingredient_id
WHERE o.vendor_id = %s AND m.is_available = TRUE
GROUP BY m.item_id, m.item_name, o.name, m.category, m.price
ORDER BY gross_margin DESC
LIMIT 5
"""

VENDOR_RECENT_REVIEWS_SQL = """
SELECT o.name AS outlet, r.rating, r.comment, r.review_date
FROM Review r
JOIN Outlet o ON o.outlet_id = r.outlet_id
WHERE o.vendor_id = %s
ORDER BY r.review_date DESC
LIMIT 20
"""


# ---------------------------------------------------------------------
# Sales alerts (Q26 in queries.sql): is an outlet's sales falling faster
# than the campus as a whole? The last 28 days up to the dashboard's "To"
# date are compared with the 28 days before. Comparing with the campus
# trend keeps a campus-wide dip (Thanksgiving break) from flagging every
# outlet. An outlet is flagged when it had at least 10 completed orders in
# the earlier window and its change is at least 15 percentage points worse
# than the campus change. For a flagged outlet the dashboard then shows
# its least-sold dishes and its 1-2 star reviews in the last 28 days.
# ---------------------------------------------------------------------
ALERT_OUTLETS_SQL = """
WITH p AS (SELECT DATE(%s) AS as_of),
outlet_orders AS (
    SELECT s.outlet_id,
           SUM(s.service_date >  p.as_of - INTERVAL 28 DAY) AS recent_orders,
           SUM(s.service_date <= p.as_of - INTERVAL 28 DAY) AS prior_orders
    FROM SalesOrder so
    JOIN Schedule s ON s.schedule_id = so.schedule_id
    CROSS JOIN p
    WHERE so.status = 'completed'
      AND s.service_date >  p.as_of - INTERVAL 56 DAY
      AND s.service_date <= p.as_of
    GROUP BY s.outlet_id
),
campus AS (
    SELECT 100 * (SUM(recent_orders) - SUM(prior_orders)) / SUM(prior_orders) AS campus_change_pct
    FROM outlet_orders
)
SELECT o.outlet_id, o.name AS outlet,
       oo.prior_orders, oo.recent_orders,
       ROUND(100 * (oo.recent_orders - oo.prior_orders) / oo.prior_orders, 1) AS outlet_change_pct,
       ROUND(c.campus_change_pct, 1) AS campus_change_pct,
       (o.active_status = 'active'
        AND oo.prior_orders >= 10
        AND 100 * (oo.recent_orders - oo.prior_orders) / oo.prior_orders
            <= c.campus_change_pct - 15) AS flagged
FROM outlet_orders oo
JOIN Outlet o ON o.outlet_id = oo.outlet_id
CROSS JOIN campus c
WHERE o.vendor_id = %s
ORDER BY outlet_change_pct
"""

ALERT_LEAST_SOLD_SQL = """
WITH p AS (SELECT DATE(%s) AS as_of)
SELECT m.item_name, m.price,
       COALESCE(SUM(CASE WHEN s.service_date >  p.as_of - INTERVAL 28 DAY THEN oi.quantity END), 0) AS recent_units,
       COALESCE(SUM(CASE WHEN s.service_date <= p.as_of - INTERVAL 28 DAY THEN oi.quantity END), 0) AS prior_units
FROM MenuItem m
CROSS JOIN p
LEFT JOIN OrderItem  oi ON oi.item_id  = m.item_id
LEFT JOIN SalesOrder so ON so.order_id = oi.order_id AND so.status = 'completed'
LEFT JOIN Schedule   s  ON s.schedule_id = so.schedule_id
                       AND s.service_date >  p.as_of - INTERVAL 56 DAY
                       AND s.service_date <= p.as_of
WHERE m.outlet_id = %s AND m.is_available = TRUE
GROUP BY m.item_id, m.item_name, m.price
ORDER BY recent_units, m.item_name
LIMIT 3
"""

ALERT_NEGATIVE_REVIEWS_SQL = """
WITH p AS (SELECT DATE(%s) AS as_of)
SELECT r.review_date, r.rating, r.comment
FROM Review r
CROSS JOIN p
WHERE r.outlet_id = %s
  AND r.rating <= 2
  AND r.review_date >  p.as_of - INTERVAL 28 DAY
  AND r.review_date <= p.as_of
ORDER BY r.review_date DESC
LIMIT 5
"""


def sales_alerts(vendor_id, as_of):
    """Flagged outlets of one vendor, each with least-sold dishes and bad reviews."""
    # Both 28-day windows must lie inside the data period, or the earlier
    # window is only partly filled and every outlet looks like it is growing.
    earliest = date.fromisoformat(DATA_PERIOD_START) + timedelta(days=55)
    if date.fromisoformat(as_of) < earliest:
        return {"as_of": as_of, "campus_change_pct": None, "outlets": [],
                "not_enough_history": True, "earliest_as_of": earliest.isoformat()}
    rows = db.query(ALERT_OUTLETS_SQL, (as_of, vendor_id))
    campus = rows[0]["campus_change_pct"] if rows else None
    flagged = []
    for r in rows:
        if not r["flagged"]:
            continue
        r = dict(r)
        r.pop("flagged")
        r["least_sold"] = db.query(ALERT_LEAST_SOLD_SQL, (as_of, r["outlet_id"]))
        r["negative_reviews"] = db.query(ALERT_NEGATIVE_REVIEWS_SQL, (as_of, r["outlet_id"]))
        flagged.append(r)
    return {"as_of": as_of, "campus_change_pct": campus, "outlets": flagged}


@app.route("/api/vendor-report")
def api_vendor_report():
    try:
        vendor_id = int(request.args["vendor_id"])
        date_from = request.args["from"]
        date_to = request.args["to"]
    except (KeyError, ValueError):
        return api_error("vendor_id, from and to are required")

    try:
        sets, _ = db.call_procedure(
            "sp_vendor_report", [vendor_id, date_from, date_to], result_sets=3, out_params=0
        )
    except pymysql.MySQLError as e:
        return api_error(e.args[1] if len(e.args) > 1 else str(e))

    summary, _procedure_outlets, top_items = sets

    outlets = db.query(VENDOR_OUTLET_SQL, (date_from, date_to, vendor_id))
    cuisines = db.query(VENDOR_CUISINE_SQL, (date_from, date_to, vendor_id))
    payments = db.query(VENDOR_PAYMENT_SQL, (date_from, date_to, vendor_id))
    ratings = db.query(VENDOR_RATINGS_SQL, (vendor_id,))
    recent_reviews = db.query(VENDOR_RECENT_REVIEWS_SQL, (vendor_id,))
    item_profitability = db.query(VENDOR_ITEM_PROFIT_SQL, (vendor_id,))
    alerts = sales_alerts(vendor_id, date_to)

    return jsonify(
        {
            "summary": to_jsonable(summary[0]) if summary else None,
            "outlets": to_jsonable(outlets),
            "cuisines": to_jsonable(cuisines),
            "payments": to_jsonable(payments),
            "top_items": to_jsonable(top_items),
            "ratings": to_jsonable(ratings),
            "recent_reviews": to_jsonable(recent_reviews),
            "item_profitability": to_jsonable(item_profitability),
            "alerts": to_jsonable(alerts),
        }
    )


if __name__ == "__main__":
    app.run(debug=True, port=5050)
