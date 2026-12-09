-- =====================================================================
-- Husky Bites - queries.sql: SQL queries (MySQL 8.0)
-- Run order: 6 (after schema.sql, data.sql, views.sql, procedures.sql)
-- Q16 needs the view v_order_details from views.sql.
-- 27 queries, each answering a business question from the proposal.
-- Q0-Q16 use the Milestone 3 tables; Q17-Q26 use the model extension.
-- Revenue counts completed orders only.
-- =====================================================================

USE husky_bites;

-- ---------------------------------------------------------------------
-- Q0. Size of the database: rows and columns in every table
-- ---------------------------------------------------------------------
SELECT t.table_name,
       t.table_rows AS approx_rows,          -- InnoDB estimate; exact counts below
       (SELECT COUNT(*) FROM information_schema.columns c
         WHERE c.table_schema = t.table_schema AND c.table_name = t.table_name) AS num_columns
FROM information_schema.tables t
WHERE t.table_schema = 'husky_bites' AND t.table_type = 'BASE TABLE'
ORDER BY approx_rows DESC;

SELECT 'Vendor' AS table_name, COUNT(*) AS exact_rows FROM Vendor
UNION ALL SELECT 'Cuisine', COUNT(*) FROM Cuisine
UNION ALL SELECT 'Location', COUNT(*) FROM Location
UNION ALL SELECT 'Customer', COUNT(*) FROM Customer
UNION ALL SELECT 'Supplier', COUNT(*) FROM Supplier
UNION ALL SELECT 'Ingredient', COUNT(*) FROM Ingredient
UNION ALL SELECT 'Outlet', COUNT(*) FROM Outlet
UNION ALL SELECT 'FoodTruck', COUNT(*) FROM FoodTruck
UNION ALL SELECT 'FixedStore', COUNT(*) FROM FixedStore
UNION ALL SELECT 'MenuItem', COUNT(*) FROM MenuItem
UNION ALL SELECT 'MenuItemIngredient', COUNT(*) FROM MenuItemIngredient
UNION ALL SELECT 'Schedule', COUNT(*) FROM Schedule
UNION ALL SELECT 'CampusEvent', COUNT(*) FROM CampusEvent
UNION ALL SELECT 'Promotion', COUNT(*) FROM Promotion
UNION ALL SELECT 'SalesOrder', COUNT(*) FROM SalesOrder
UNION ALL SELECT 'OrderItem', COUNT(*) FROM OrderItem
UNION ALL SELECT 'Payment', COUNT(*) FROM Payment
UNION ALL SELECT 'Review', COUNT(*) FROM Review
UNION ALL SELECT 'FavoriteOutlet', COUNT(*) FROM FavoriteOutlet
UNION ALL SELECT 'Friendship', COUNT(*) FROM Friendship
UNION ALL SELECT 'Purchase', COUNT(*) FROM Purchase
UNION ALL SELECT 'PurchaseItem', COUNT(*) FROM PurchaseItem;


-- ---------------------------------------------------------------------
-- Q1. Customer view: which outlets are open right now near me?
--     Open outlets at a given date and time, nearest first, then best rated.
--     (ST_Distance_Sphere returns metres.)
-- ---------------------------------------------------------------------
SET @my_lat = 42.3390, @my_lon = -71.0900, @when = '2026-11-12 12:30:00';

SELECT o.name                AS outlet,
       c.name                AS cuisine,
       o.outlet_type,
       l.name                AS location,
       s.start_time,
       s.end_time,
       o.avg_rating,
       ROUND(ST_Distance_Sphere(POINT(l.longitude, l.latitude),
                                POINT(@my_lon, @my_lat))) AS distance_m
FROM Schedule s
JOIN Outlet   o ON o.outlet_id   = s.outlet_id
JOIN Cuisine  c ON c.cuisine_id  = o.cuisine_id
JOIN Location l ON l.location_id = s.location_id
WHERE s.service_date = DATE(@when)
  AND TIME(@when) BETWEEN s.start_time AND s.end_time
  AND o.active_status = 'active'
ORDER BY distance_m, o.avg_rating DESC;


-- ---------------------------------------------------------------------
-- Q2. Top 10 best-rated outlets (at least 30 reviews)
-- ---------------------------------------------------------------------
SELECT o.name AS outlet,
       c.name AS cuisine,
       COUNT(r.review_id)      AS num_reviews,
       ROUND(AVG(r.rating), 2) AS avg_rating,
       SUM(r.rating = 5)       AS five_star_reviews
FROM Outlet o
JOIN Review  r ON r.outlet_id  = o.outlet_id
JOIN Cuisine c ON c.cuisine_id = o.cuisine_id
GROUP BY o.outlet_id, o.name, c.name
HAVING COUNT(r.review_id) >= 30
ORDER BY avg_rating DESC, num_reviews DESC
LIMIT 10;


-- ---------------------------------------------------------------------
-- Q3. Top 10 best-selling menu items by revenue
-- ---------------------------------------------------------------------
SELECT m.item_name,
       o.name                 AS outlet,
       m.category,
       SUM(oi.quantity)       AS units_sold,
       SUM(oi.line_total)     AS revenue,
       m.price                AS current_price
FROM OrderItem oi
JOIN SalesOrder so ON so.order_id = oi.order_id
JOIN MenuItem   m  ON m.item_id   = oi.item_id
JOIN Outlet     o  ON o.outlet_id = m.outlet_id
WHERE so.status = 'completed'
GROUP BY m.item_id, m.item_name, o.name, m.category, m.price
ORDER BY revenue DESC
LIMIT 10;


-- ---------------------------------------------------------------------
-- Q4. Vendor view: which locations and meal periods bring the most orders?
-- ---------------------------------------------------------------------
SELECT l.name AS location,
       l.campus_area,
       CASE
           WHEN HOUR(so.order_datetime) < 11 THEN 'breakfast'
           WHEN HOUR(so.order_datetime) < 15 THEN 'lunch'
           WHEN HOUR(so.order_datetime) < 17 THEN 'afternoon'
           ELSE 'dinner'
       END AS meal_period,
       COUNT(*)                         AS num_orders,
       ROUND(SUM(so.total_amount), 2)   AS revenue,
       ROUND(AVG(so.total_amount), 2)   AS avg_order_value
FROM SalesOrder so
JOIN Schedule s ON s.schedule_id = so.schedule_id
JOIN Location l ON l.location_id = s.location_id
WHERE so.status = 'completed'
GROUP BY l.location_id, l.name, l.campus_area, meal_period
ORDER BY revenue DESC
LIMIT 15;


-- ---------------------------------------------------------------------
-- Q5. Is each vendor making a profit?  Revenue minus supply cost.
--     Separate CTEs avoid double counting when joining orders and purchases.
-- ---------------------------------------------------------------------
WITH vendor_revenue AS (
    SELECT o.vendor_id, SUM(so.total_amount) AS revenue
    FROM SalesOrder so
    JOIN Schedule s ON s.schedule_id = so.schedule_id
    JOIN Outlet   o ON o.outlet_id   = s.outlet_id
    WHERE so.status = 'completed'
    GROUP BY o.vendor_id
),
vendor_cost AS (
    SELECT vendor_id, SUM(total_cost) AS supply_cost
    FROM Purchase
    GROUP BY vendor_id
)
SELECT v.vendor_id,
       v.business_name,
       v.status,
       COALESCE(r.revenue, 0)                              AS revenue,
       COALESCE(c.supply_cost, 0)                          AS supply_cost,
       COALESCE(r.revenue, 0) - COALESCE(c.supply_cost, 0) AS profit,
       ROUND(100 * (COALESCE(r.revenue, 0) - COALESCE(c.supply_cost, 0))
                 / NULLIF(r.revenue, 0), 1)                AS margin_pct
FROM Vendor v
LEFT JOIN vendor_revenue r ON r.vendor_id = v.vendor_id
LEFT JOIN vendor_cost    c ON c.vendor_id = v.vendor_id
ORDER BY profit DESC;


-- ---------------------------------------------------------------------
-- Q6. Monthly revenue trend by outlet type, with month-over-month growth
--     (window function LAG). November 2026 is a partial month.
-- ---------------------------------------------------------------------
WITH monthly AS (
    SELECT DATE_FORMAT(so.order_datetime, '%Y-%m') AS month,
           o.outlet_type,
           SUM(so.total_amount) AS revenue
    FROM SalesOrder so
    JOIN Schedule s ON s.schedule_id = so.schedule_id
    JOIN Outlet   o ON o.outlet_id   = s.outlet_id
    WHERE so.status = 'completed'
    GROUP BY month, o.outlet_type
)
SELECT month,
       outlet_type,
       revenue,
       LAG(revenue) OVER (PARTITION BY outlet_type ORDER BY month) AS prev_month_revenue,
       ROUND(100 * (revenue - LAG(revenue) OVER (PARTITION BY outlet_type ORDER BY month))
                 / LAG(revenue) OVER (PARTITION BY outlet_type ORDER BY month), 1) AS growth_pct
FROM monthly
ORDER BY outlet_type, month;


-- ---------------------------------------------------------------------
-- Q7. Busiest days and hours (for staffing and scheduling)
-- ---------------------------------------------------------------------
SELECT s.day_of_week,
       HOUR(so.order_datetime) AS hour_of_day,
       COUNT(*)                AS num_orders
FROM SalesOrder so
JOIN Schedule s ON s.schedule_id = so.schedule_id
GROUP BY s.day_of_week, hour_of_day
ORDER BY FIELD(s.day_of_week, 'Monday', 'Tuesday', 'Wednesday', 'Thursday',
               'Friday', 'Saturday', 'Sunday'),
         hour_of_day;


-- ---------------------------------------------------------------------
-- Q8. Customer segments: how do students, professors and staff spend?
-- ---------------------------------------------------------------------
SELECT c.customer_type,
       COUNT(DISTINCT c.customer_id)                           AS customers,
       COUNT(so.order_id)                                      AS orders,
       ROUND(COUNT(so.order_id) / COUNT(DISTINCT c.customer_id), 1) AS orders_per_customer,
       ROUND(AVG(so.total_amount), 2)                          AS avg_order_value,
       ROUND(SUM(so.total_amount), 2)                          AS total_spent
FROM Customer c
JOIN SalesOrder so ON so.customer_id = c.customer_id
WHERE so.status = 'completed'
GROUP BY c.customer_type
ORDER BY total_spent DESC;


-- ---------------------------------------------------------------------
-- Q9. Top 3 spenders in every department (window function RANK)
-- ---------------------------------------------------------------------
WITH spending AS (
    SELECT c.department,
           c.name,
           c.customer_type,
           SUM(so.total_amount) AS total_spent,
           RANK() OVER (PARTITION BY c.department
                        ORDER BY SUM(so.total_amount) DESC) AS rank_in_department
    FROM Customer c
    JOIN SalesOrder so ON so.customer_id = c.customer_id
    WHERE so.status = 'completed'
    GROUP BY c.customer_id, c.department, c.name, c.customer_type
)
SELECT department, rank_in_department, name, customer_type, total_spent
FROM spending
WHERE rank_in_department <= 3
ORDER BY department, rank_in_department;


-- ---------------------------------------------------------------------
-- Q10. Supplier spending: share of all purchases and vendors served
-- ---------------------------------------------------------------------
SELECT sp.name AS supplier,
       sp.supplier_type,
       sp.region,
       COUNT(p.purchase_id)            AS num_purchases,
       COUNT(DISTINCT p.vendor_id)     AS vendors_served,
       SUM(p.total_cost)               AS total_spend,
       ROUND(100 * SUM(p.total_cost) / SUM(SUM(p.total_cost)) OVER (), 2) AS share_of_spend_pct
FROM Supplier sp
JOIN Purchase p ON p.supplier_id = sp.supplier_id
GROUP BY sp.supplier_id, sp.name, sp.supplier_type, sp.region
ORDER BY total_spend DESC;


-- ---------------------------------------------------------------------
-- Q11. Vegetarian share of sales for each cuisine
-- ---------------------------------------------------------------------
SELECT cu.name AS cuisine,
       SUM(oi.line_total)                                         AS revenue,
       SUM(CASE WHEN m.is_vegetarian THEN oi.line_total ELSE 0 END) AS veg_revenue,
       ROUND(100 * SUM(CASE WHEN m.is_vegetarian THEN oi.line_total ELSE 0 END)
                 / SUM(oi.line_total), 1)                         AS veg_share_pct
FROM OrderItem oi
JOIN SalesOrder so ON so.order_id   = oi.order_id
JOIN MenuItem   m  ON m.item_id     = oi.item_id
JOIN Outlet     o  ON o.outlet_id   = m.outlet_id
JOIN Cuisine    cu ON cu.cuisine_id = o.cuisine_id
WHERE so.status = 'completed'
GROUP BY cu.cuisine_id, cu.name
ORDER BY veg_share_pct DESC;


-- ---------------------------------------------------------------------
-- Q12. Outlets with the highest cancellation rate (at least 100 orders)
-- ---------------------------------------------------------------------
SELECT o.name AS outlet,
       COUNT(*)                          AS total_orders,
       SUM(so.status = 'cancelled')      AS cancelled_orders,
       ROUND(100 * SUM(so.status = 'cancelled') / COUNT(*), 1) AS cancel_rate_pct
FROM SalesOrder so
JOIN Schedule s ON s.schedule_id = so.schedule_id
JOIN Outlet   o ON o.outlet_id   = s.outlet_id
GROUP BY o.outlet_id, o.name
HAVING COUNT(*) >= 100
ORDER BY cancel_rate_pct DESC
LIMIT 10;


-- ---------------------------------------------------------------------
-- Q13. Price history: order lines sold at a price different from today's
--      menu price (shows why unit_price is stored in OrderItem)
-- ---------------------------------------------------------------------
SELECT m.item_name,
       o.name                     AS outlet,
       m.price                    AS current_price,
       MIN(oi.unit_price)         AS lowest_price_paid,
       COUNT(*)                   AS lines_at_old_price,
       MIN(DATE(so.order_datetime)) AS first_sale_at_old_price
FROM OrderItem oi
JOIN MenuItem   m  ON m.item_id   = oi.item_id
JOIN Outlet     o  ON o.outlet_id = m.outlet_id
JOIN SalesOrder so ON so.order_id = oi.order_id
WHERE oi.unit_price <> m.price
GROUP BY m.item_id, m.item_name, o.name, m.price
ORDER BY lines_at_old_price DESC
LIMIT 10;


-- ---------------------------------------------------------------------
-- Q14. Popular but poorly rated: outlets with above-average revenue but a
--      below-average rating (nested subqueries)
-- ---------------------------------------------------------------------
SELECT o.name AS outlet, o.avg_rating, t.revenue
FROM Outlet o
JOIN (SELECT s.outlet_id, SUM(so.total_amount) AS revenue
      FROM SalesOrder so
      JOIN Schedule s ON s.schedule_id = so.schedule_id
      WHERE so.status = 'completed'
      GROUP BY s.outlet_id) t ON t.outlet_id = o.outlet_id
WHERE o.avg_rating < (SELECT AVG(avg_rating) FROM Outlet)
  AND t.revenue > (SELECT AVG(x.revenue)
                   FROM (SELECT s.outlet_id, SUM(so.total_amount) AS revenue
                         FROM SalesOrder so
                         JOIN Schedule s ON s.schedule_id = so.schedule_id
                         WHERE so.status = 'completed'
                         GROUP BY s.outlet_id) x)
ORDER BY t.revenue DESC;


-- ---------------------------------------------------------------------
-- Q15. Registered customers who have never placed an order (NOT EXISTS)
--      Shows the 0..N minimum on Customer-SalesOrder.
-- ---------------------------------------------------------------------
SELECT c.customer_id, c.name, c.customer_type, c.department, c.registration_date
FROM Customer c
WHERE NOT EXISTS (SELECT 1 FROM SalesOrder so WHERE so.customer_id = c.customer_id)
ORDER BY c.registration_date;


-- ---------------------------------------------------------------------
-- Q16. Order detail report, using the view v_order_details
--      (created in views.sql: 9 tables joined, 17 columns, one row per
--      order line), then a daily summary built on the same view.
-- ---------------------------------------------------------------------
-- Full detail of the 20 most recent order lines
SELECT * FROM v_order_details ORDER BY order_datetime DESC, line_nr LIMIT 20;

-- Daily sales summary built on the view
SELECT DATE(order_datetime)      AS sales_date,
       COUNT(DISTINCT order_id)  AS orders,
       SUM(quantity)             AS items_sold,
       SUM(line_total)           AS revenue
FROM v_order_details
WHERE order_status = 'completed'
GROUP BY sales_date
ORDER BY sales_date DESC
LIMIT 14;


-- =====================================================================
-- Queries on the model extension
-- =====================================================================

-- ---------------------------------------------------------------------
-- Q17. Allergy-safe options: dishes without a given allergen at outlets
--      that are open at a given time (NOT EXISTS on the recipe)
-- ---------------------------------------------------------------------
SET @avoid = 'peanut', @when = '2026-11-12 12:30:00';

SELECT o.name AS outlet,
       l.name AS location,
       m.item_name,
       m.price,
       m.is_vegetarian,
       o.avg_rating
FROM Schedule s
JOIN Outlet   o ON o.outlet_id   = s.outlet_id
JOIN Location l ON l.location_id = s.location_id
JOIN MenuItem m ON m.outlet_id   = s.outlet_id
WHERE s.service_date = DATE(@when)
  AND TIME(@when) BETWEEN s.start_time AND s.end_time
  AND o.active_status = 'active'
  AND m.is_available = TRUE
  AND NOT EXISTS (SELECT 1
                  FROM MenuItemIngredient mi
                  JOIN Ingredient i ON i.ingredient_id = mi.ingredient_id
                  WHERE mi.item_id = m.item_id AND i.allergen = @avoid)
ORDER BY o.avg_rating DESC, m.price;


-- ---------------------------------------------------------------------
-- Q18. Food cost and margin of every dish, with its allergens
-- ---------------------------------------------------------------------
SELECT m.item_name,
       o.name AS outlet,
       m.price,
       ROUND(SUM(mi.quantity_per_serving * i.cost_per_unit), 2)               AS food_cost,
       ROUND(m.price - SUM(mi.quantity_per_serving * i.cost_per_unit), 2)     AS gross_margin,
       ROUND(100 * SUM(mi.quantity_per_serving * i.cost_per_unit) / m.price, 1) AS food_cost_pct,
       GROUP_CONCAT(DISTINCT i.allergen ORDER BY i.allergen SEPARATOR ', ')    AS allergens
FROM MenuItem m
JOIN Outlet             o  ON o.outlet_id      = m.outlet_id
JOIN MenuItemIngredient mi ON mi.item_id       = m.item_id
JOIN Ingredient         i  ON i.ingredient_id  = mi.ingredient_id
GROUP BY m.item_id, m.item_name, o.name, m.price
ORDER BY food_cost_pct DESC
LIMIT 15;


-- ---------------------------------------------------------------------
-- Q19. Do campus events bring more orders?  Average orders per food
--      truck slot on event days vs normal days, by event type
-- ---------------------------------------------------------------------
WITH slot AS (
    SELECT s.schedule_id, s.location_id, s.service_date, COUNT(so.order_id) AS orders
    FROM Schedule s
    JOIN FoodTruck ft ON ft.outlet_id = s.outlet_id
    LEFT JOIN SalesOrder so ON so.schedule_id = s.schedule_id
    GROUP BY s.schedule_id, s.location_id, s.service_date
)
SELECT COALESCE(e.event_type, 'no event')  AS event_type,
       COUNT(*)                            AS truck_slots,
       ROUND(AVG(slot.orders), 2)          AS avg_orders_per_slot
FROM slot
LEFT JOIN CampusEvent e
       ON e.location_id = slot.location_id AND e.event_date = slot.service_date
GROUP BY COALESCE(e.event_type, 'no event')
ORDER BY avg_orders_per_slot DESC;


-- ---------------------------------------------------------------------
-- Q20. Promotion effectiveness: daily orders of the outlet during the
--      promotion vs outside it, and how often the code was used
-- ---------------------------------------------------------------------
WITH outlet_day AS (
    SELECT s.outlet_id, s.service_date, COUNT(so.order_id) AS orders
    FROM Schedule s
    JOIN SalesOrder so ON so.schedule_id = s.schedule_id
    WHERE so.status = 'completed'
    GROUP BY s.outlet_id, s.service_date
)
SELECT p.code,
       o.name AS outlet,
       p.discount_pct,
       p.start_date,
       p.end_date,
       ROUND(AVG(CASE WHEN od.service_date BETWEEN p.start_date AND p.end_date
                      THEN od.orders END), 1)                      AS daily_orders_during,
       ROUND(AVG(CASE WHEN od.service_date NOT BETWEEN p.start_date AND p.end_date
                      THEN od.orders END), 1)                      AS daily_orders_outside,
       ROUND(AVG(CASE WHEN od.service_date BETWEEN p.start_date AND p.end_date
                      THEN od.orders END)
           - AVG(CASE WHEN od.service_date NOT BETWEEN p.start_date AND p.end_date
                      THEN od.orders END), 1)                      AS uplift,
       (SELECT COUNT(*) FROM SalesOrder x WHERE x.promotion_id = p.promotion_id) AS times_code_used
FROM Promotion p
JOIN Outlet     o  ON o.outlet_id  = p.outlet_id
JOIN outlet_day od ON od.outlet_id = p.outlet_id
GROUP BY p.promotion_id, p.code, o.name, p.discount_pct, p.start_date, p.end_date
ORDER BY uplift DESC
LIMIT 10;


-- ---------------------------------------------------------------------
-- Q21. Social recommendations: outlets my friends favorited that I have
--      never ordered from (unary M:N Friendship).  The same question is
--      a short graph pattern in Neo4j.
-- ---------------------------------------------------------------------
SET @customer = 195;   -- an Arts and Design student with 9 friends

WITH my_friends AS (
    SELECT customer_id_2 AS friend_id FROM Friendship WHERE customer_id_1 = @customer
    UNION
    SELECT customer_id_1 FROM Friendship WHERE customer_id_2 = @customer
)
SELECT o.name AS outlet,
       c.name AS cuisine,
       o.avg_rating,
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
                  WHERE so.customer_id = @customer AND s.outlet_id = o.outlet_id)
GROUP BY o.outlet_id, o.name, c.name, o.avg_rating
ORDER BY friends_who_favorite DESC, o.avg_rating DESC
LIMIT 10;


-- ---------------------------------------------------------------------
-- Q22. Food truck utilization (subclass FoodTruck): orders per service
--      hour compared with each truck's capacity
-- ---------------------------------------------------------------------
WITH slot AS (
    SELECT s.schedule_id, s.outlet_id,
           TIME_TO_SEC(TIMEDIFF(s.end_time, s.start_time)) / 3600 AS hours,
           COUNT(so.order_id) AS orders
    FROM Schedule s
    LEFT JOIN SalesOrder so ON so.schedule_id = s.schedule_id
    GROUP BY s.schedule_id, s.outlet_id, s.start_time, s.end_time
)
SELECT o.name AS truck,
       ft.plate_no,
       ft.max_orders_per_hour,
       ROUND(SUM(slot.orders) / SUM(slot.hours), 2)                              AS orders_per_hour,
       ROUND(100 * SUM(slot.orders) / SUM(slot.hours) / ft.max_orders_per_hour, 1) AS utilization_pct
FROM slot
JOIN FoodTruck ft ON ft.outlet_id = slot.outlet_id
JOIN Outlet    o  ON o.outlet_id  = slot.outlet_id
GROUP BY o.outlet_id, o.name, ft.plate_no, ft.max_orders_per_hour
ORDER BY utilization_pct DESC
LIMIT 10;


-- ---------------------------------------------------------------------
-- Q23. Fixed store performance (subclass FixedStore): revenue per
--      square foot and per seat
-- ---------------------------------------------------------------------
SELECT o.name AS store,
       fs.building_name,
       fs.square_feet,
       fs.seating_capacity,
       SUM(so.total_amount)                                         AS revenue,
       ROUND(SUM(so.total_amount) / fs.square_feet, 2)              AS revenue_per_sqft,
       ROUND(SUM(so.total_amount) / NULLIF(fs.seating_capacity, 0), 2) AS revenue_per_seat
FROM FixedStore fs
JOIN Outlet     o  ON o.outlet_id    = fs.outlet_id
JOIN Schedule   s  ON s.outlet_id    = fs.outlet_id
JOIN SalesOrder so ON so.schedule_id = s.schedule_id AND so.status = 'completed'
GROUP BY o.outlet_id, o.name, fs.building_name, fs.square_feet, fs.seating_capacity
ORDER BY revenue_per_sqft DESC;


-- ---------------------------------------------------------------------
-- Q24. Tipping behaviour by payment method and card brand (1:1 Payment)
-- ---------------------------------------------------------------------
SELECT so.payment_method,
       COALESCE(p.card_brand, '(cash)')          AS card_brand,
       COUNT(*)                                  AS payments,
       ROUND(100 * AVG(p.tip_amount > 0), 1)     AS pct_with_tip,
       ROUND(AVG(NULLIF(p.tip_amount, 0)), 2)    AS avg_tip_when_tipping,
       SUM(p.tip_amount)                         AS total_tips
FROM Payment p
JOIN SalesOrder so ON so.order_id = p.order_id
WHERE p.payment_status = 'approved'
GROUP BY so.payment_method, COALESCE(p.card_brand, '(cash)')
ORDER BY total_tips DESC;


-- ---------------------------------------------------------------------
-- Q25. Supply chain: where the money goes, ingredient by ingredient
-- ---------------------------------------------------------------------
SELECT i.name AS ingredient,
       i.category,
       i.allergen,
       SUM(pi.quantity)               AS quantity_bought,
       i.unit,
       SUM(pi.line_cost)              AS spend,
       COUNT(DISTINCT p.supplier_id)  AS suppliers,
       COUNT(DISTINCT p.vendor_id)    AS vendors,
       (SELECT COUNT(*) FROM MenuItemIngredient mi
         WHERE mi.ingredient_id = i.ingredient_id) AS dishes_using_it
FROM Ingredient i
JOIN PurchaseItem pi ON pi.ingredient_id = i.ingredient_id
JOIN Purchase     p  ON p.purchase_id    = pi.purchase_id
GROUP BY i.ingredient_id, i.name, i.category, i.allergen, i.unit
ORDER BY spend DESC
LIMIT 15;


-- ---------------------------------------------------------------------
-- Q26. Sales alert: which outlets are losing sales faster than the
--      campus, and for one of them, which dishes sell least and what do
--      unhappy customers say?  Completed orders in the last 28 days up to
--      @as_of are compared with the 28 days before.  Comparing with the
--      campus-wide change keeps a dip that hits everyone (Thanksgiving
--      break) from flagging every outlet.  Flag: at least 10 orders in the
--      earlier window and a change at least 15 points worse than campus.
--      @as_of must be 2026-10-26 or later, so both windows hold data.
--      The vendor dashboard shows the same three results as "Sales alerts".
-- ---------------------------------------------------------------------
SET @as_of = '2026-12-10';

-- Q26a. Outlets falling behind the campus trend
WITH outlet_orders AS (
    SELECT s.outlet_id,
           SUM(s.service_date >  @as_of - INTERVAL 28 DAY) AS recent_orders,
           SUM(s.service_date <= @as_of - INTERVAL 28 DAY) AS prior_orders
    FROM SalesOrder so
    JOIN Schedule s ON s.schedule_id = so.schedule_id
    WHERE so.status = 'completed'
      AND s.service_date >  @as_of - INTERVAL 56 DAY
      AND s.service_date <= @as_of
    GROUP BY s.outlet_id
),
campus AS (
    SELECT 100 * (SUM(recent_orders) - SUM(prior_orders)) / SUM(prior_orders) AS campus_change_pct
    FROM outlet_orders
)
SELECT v.business_name AS vendor,
       o.name          AS outlet,
       oo.prior_orders,
       oo.recent_orders,
       ROUND(100 * (oo.recent_orders - oo.prior_orders) / oo.prior_orders, 1) AS outlet_change_pct,
       ROUND(c.campus_change_pct, 1)                                          AS campus_change_pct
FROM outlet_orders oo
JOIN Outlet o ON o.outlet_id = oo.outlet_id
JOIN Vendor v ON v.vendor_id = o.vendor_id
CROSS JOIN campus c
WHERE o.active_status = 'active'
  AND oo.prior_orders >= 10
  AND 100 * (oo.recent_orders - oo.prior_orders) / oo.prior_orders <= c.campus_change_pct - 15
ORDER BY outlet_change_pct;

-- Q26b. Least-sold dishes of one flagged outlet (0 if not sold at all)
SET @outlet = (SELECT outlet_id FROM Outlet WHERE name = 'Lucky Bistro Truck');

SELECT m.item_name,
       m.price,
       COALESCE(SUM(CASE WHEN s.service_date >  @as_of - INTERVAL 28 DAY THEN oi.quantity END), 0) AS recent_units,
       COALESCE(SUM(CASE WHEN s.service_date <= @as_of - INTERVAL 28 DAY THEN oi.quantity END), 0) AS prior_units
FROM MenuItem m
LEFT JOIN OrderItem  oi ON oi.item_id  = m.item_id
LEFT JOIN SalesOrder so ON so.order_id = oi.order_id AND so.status = 'completed'
LEFT JOIN Schedule   s  ON s.schedule_id = so.schedule_id
                       AND s.service_date >  @as_of - INTERVAL 56 DAY
                       AND s.service_date <= @as_of
WHERE m.outlet_id = @outlet AND m.is_available = TRUE
GROUP BY m.item_id, m.item_name, m.price
ORDER BY recent_units, m.item_name
LIMIT 3;

-- Q26c. Negative feedback (1-2 stars) for the same outlet in the last 28 days
SELECT r.review_date, r.rating, r.comment
FROM Review r
WHERE r.outlet_id = @outlet
  AND r.rating <= 2
  AND r.review_date >  @as_of - INTERVAL 28 DAY
  AND r.review_date <= @as_of
ORDER BY r.review_date DESC
LIMIT 5;
