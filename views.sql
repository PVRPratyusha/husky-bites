-- =====================================================================
-- Husky Bites - views.sql: views (MySQL 8.0 or later)
-- Run order: 3 (after schema.sql and data.sql)
--
-- A view is a saved query that can be used like a read-only table.
-- Views here hide complex joins and calculations, so reports and the
-- application can use simple SELECT statements.
--
--   v_outlet_summary      one row per outlet: superclass + subclass details
--   v_order_details       one row per order line, with every related name
--   v_vendor_performance  revenue, supply cost and profit per vendor
--   v_menu_item_profile   food cost, margin and allergens per menu item
--   v_customer_activity   orders, spending, favorites, friends per customer
-- =====================================================================

USE husky_bites;

-- ---------------------------------------------------------------------
-- 1. v_outlet_summary
--    Re-assembles the specialization: Outlet (superclass) with the
--    attributes of FoodTruck or FixedStore (subclasses). LEFT JOINs are
--    used because each outlet appears in only one of the two subclasses;
--    the other subclass columns are NULL.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW v_outlet_summary AS
SELECT o.outlet_id,
       o.name                 AS outlet,
       v.business_name        AS vendor,
       c.name                 AS cuisine,
       o.outlet_type,
       o.active_status,
       o.avg_rating,
       (SELECT COUNT(*) FROM Review r
         WHERE r.outlet_id = o.outlet_id)                         AS num_reviews,
       (SELECT COUNT(*) FROM MenuItem m
         WHERE m.outlet_id = o.outlet_id AND m.is_available = TRUE) AS available_items,
       ft.plate_no,                  -- food trucks only
       ft.max_orders_per_hour,       -- food trucks only
       fs.building_name,             -- fixed stores only
       fs.seating_capacity           -- fixed stores only
FROM Outlet o
JOIN Vendor  v ON v.vendor_id  = o.vendor_id
JOIN Cuisine c ON c.cuisine_id = o.cuisine_id
LEFT JOIN FoodTruck  ft ON ft.outlet_id = o.outlet_id
LEFT JOIN FixedStore fs ON fs.outlet_id = o.outlet_id;


-- ---------------------------------------------------------------------
-- 2. v_order_details
--    One row per order line, joining 9 tables (17 columns). The base for
--    sales reports, so they do not repeat the same joins.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW v_order_details AS
SELECT so.order_id,
       oi.line_nr,
       so.order_datetime,
       so.status            AS order_status,
       so.payment_method,
       c.name               AS customer_name,
       c.customer_type,
       o.name               AS outlet,
       o.outlet_type,
       cu.name              AS cuisine,
       l.name               AS location,
       m.item_name,
       oi.quantity,
       oi.unit_price,
       oi.line_total,
       pr.code              AS promotion_code,
       pm.tip_amount
FROM SalesOrder so
JOIN OrderItem oi ON oi.order_id   = so.order_id
JOIN Customer  c  ON c.customer_id = so.customer_id
JOIN Schedule  s  ON s.schedule_id = so.schedule_id
JOIN Location  l  ON l.location_id = s.location_id
JOIN Outlet    o  ON o.outlet_id   = s.outlet_id
JOIN Cuisine   cu ON cu.cuisine_id = o.cuisine_id
JOIN MenuItem  m  ON m.item_id     = oi.item_id
LEFT JOIN Promotion pr ON pr.promotion_id = so.promotion_id
LEFT JOIN Payment   pm ON pm.order_id     = so.order_id;


-- ---------------------------------------------------------------------
-- 3. v_vendor_performance
--    Answers the proposal's question "is the vendor making a profit?".
--    Revenue and cost are aggregated in separate CTEs before joining,
--    so neither is double counted (join fan-out).
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW v_vendor_performance AS
WITH vendor_outlets AS (
    SELECT vendor_id,
           COUNT(*)                     AS outlets,
           SUM(active_status = 'active') AS active_outlets
    FROM Outlet
    GROUP BY vendor_id
),
vendor_revenue AS (
    SELECT o.vendor_id,
           COUNT(*)             AS completed_orders,
           SUM(so.total_amount) AS revenue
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
       COALESCE(vo.outlets, 0)           AS outlets,
       COALESCE(vo.active_outlets, 0)    AS active_outlets,
       COALESCE(vr.completed_orders, 0)  AS completed_orders,
       COALESCE(vr.revenue, 0)           AS revenue,
       COALESCE(vc.supply_cost, 0)       AS supply_cost,
       COALESCE(vr.revenue, 0) - COALESCE(vc.supply_cost, 0) AS profit,
       ROUND(100 * (COALESCE(vr.revenue, 0) - COALESCE(vc.supply_cost, 0))
                 / NULLIF(vr.revenue, 0), 1)                 AS margin_pct
FROM Vendor v
LEFT JOIN vendor_outlets vo ON vo.vendor_id = v.vendor_id
LEFT JOIN vendor_revenue vr ON vr.vendor_id = v.vendor_id
LEFT JOIN vendor_cost    vc ON vc.vendor_id = v.vendor_id;


-- ---------------------------------------------------------------------
-- 4. v_menu_item_profile
--    Food cost, gross margin and allergens of every menu item, computed
--    from its recipe (MenuItemIngredient) and ingredient costs.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW v_menu_item_profile AS
SELECT m.item_id,
       m.item_name,
       o.name                AS outlet,
       cu.name               AS cuisine,
       m.category,
       m.price,
       m.is_vegetarian,
       m.is_available,
       COUNT(*)              AS num_ingredients,
       ROUND(SUM(mi.quantity_per_serving * i.cost_per_unit), 2)                 AS food_cost,
       ROUND(m.price - SUM(mi.quantity_per_serving * i.cost_per_unit), 2)       AS gross_margin,
       ROUND(100 * SUM(mi.quantity_per_serving * i.cost_per_unit) / m.price, 1) AS food_cost_pct,
       COALESCE(GROUP_CONCAT(DISTINCT i.allergen ORDER BY i.allergen SEPARATOR ', '),
                'none')     AS allergens
FROM MenuItem m
JOIN Outlet             o  ON o.outlet_id     = m.outlet_id
JOIN Cuisine            cu ON cu.cuisine_id   = o.cuisine_id
JOIN MenuItemIngredient mi ON mi.item_id      = m.item_id
JOIN Ingredient         i  ON i.ingredient_id = mi.ingredient_id
GROUP BY m.item_id, m.item_name, o.name, cu.name, m.category, m.price,
         m.is_vegetarian, m.is_available;


-- ---------------------------------------------------------------------
-- 5. v_customer_activity
--    One row per customer with their activity. Each measure is
--    aggregated in its own derived table before joining (no fan-out).
--    Also the starting point for the MongoDB and Neo4j exports.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW v_customer_activity AS
SELECT c.customer_id,
       c.name,
       c.customer_type,
       c.department,
       c.registration_date,
       COALESCE(ord.completed_orders, 0) AS completed_orders,
       COALESCE(ord.total_spent, 0)      AS total_spent,
       ord.last_order,
       COALESCE(fav.favorites, 0)        AS favorite_outlets,
       COALESCE(fr.friends, 0)           AS friends,
       COALESCE(rv.reviews, 0)           AS reviews_written
FROM Customer c
LEFT JOIN (SELECT customer_id,
                  COUNT(*)            AS completed_orders,
                  SUM(total_amount)   AS total_spent,
                  MAX(order_datetime) AS last_order
           FROM SalesOrder
           WHERE status = 'completed'
           GROUP BY customer_id) ord ON ord.customer_id = c.customer_id
LEFT JOIN (SELECT customer_id, COUNT(*) AS favorites
           FROM FavoriteOutlet
           GROUP BY customer_id) fav ON fav.customer_id = c.customer_id
LEFT JOIN (SELECT customer_id, COUNT(*) AS friends
           FROM (SELECT customer_id_1 AS customer_id FROM Friendship
                 UNION ALL
                 SELECT customer_id_2 FROM Friendship) f
           GROUP BY customer_id) fr ON fr.customer_id = c.customer_id
LEFT JOIN (SELECT customer_id, COUNT(*) AS reviews
           FROM Review
           GROUP BY customer_id) rv ON rv.customer_id = c.customer_id;


-- ---------------------------------------------------------------------
-- Try the views (examples)
-- ---------------------------------------------------------------------
-- SELECT * FROM v_outlet_summary WHERE outlet_type = 'fixed store';
-- SELECT * FROM v_order_details ORDER BY order_datetime DESC LIMIT 20;
-- SELECT * FROM v_vendor_performance ORDER BY profit DESC;
-- SELECT * FROM v_menu_item_profile WHERE allergens NOT LIKE '%peanut%' ORDER BY gross_margin DESC;
-- SELECT * FROM v_customer_activity ORDER BY total_spent DESC LIMIT 10;
