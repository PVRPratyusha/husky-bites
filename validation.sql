-- =====================================================================
-- Husky Bites - validation.sql: data validation checks
-- Run order: 5
-- Rules that keys and CHECK constraints cannot enforce across tables.
-- Every check returns the number of violating rows: all should be 0.
-- Run after loading the data (schema.sql and data.sql).
-- =====================================================================

USE husky_bites;

SELECT 'V01 every vendor owns at least one outlet (owns 1..N)' AS check_name,
       COUNT(*) AS violations
FROM Vendor v
WHERE NOT EXISTS (SELECT 1 FROM Outlet o WHERE o.vendor_id = v.vendor_id)

UNION ALL
SELECT 'V02 every order has at least one order line (contains 1..N)',
       COUNT(*)
FROM SalesOrder so
WHERE NOT EXISTS (SELECT 1 FROM OrderItem oi WHERE oi.order_id = so.order_id)

UNION ALL
SELECT 'V03 every vendor makes at least one purchase (makes 1..N)',
       COUNT(*)
FROM Vendor v
WHERE NOT EXISTS (SELECT 1 FROM Purchase p WHERE p.vendor_id = v.vendor_id)

UNION ALL
SELECT 'V04 every supplier fills at least one purchase (supplies 1..N)',
       COUNT(*)
FROM Supplier s
WHERE NOT EXISTS (SELECT 1 FROM Purchase p WHERE p.supplier_id = s.supplier_id)

UNION ALL
SELECT 'V05 every purchase has at least one purchase line',
       COUNT(*)
FROM Purchase p
WHERE NOT EXISTS (SELECT 1 FROM PurchaseItem pi WHERE pi.purchase_id = p.purchase_id)

UNION ALL
SELECT 'V06 specialization is total: every outlet is a truck or a store',
       COUNT(*)
FROM Outlet o
WHERE NOT EXISTS (SELECT 1 FROM FoodTruck  t WHERE t.outlet_id = o.outlet_id)
  AND NOT EXISTS (SELECT 1 FROM FixedStore f WHERE f.outlet_id = o.outlet_id)

UNION ALL
SELECT 'V07 specialization is disjoint: no outlet is both',
       COUNT(*)
FROM FoodTruck t
JOIN FixedStore f ON f.outlet_id = t.outlet_id

UNION ALL
SELECT 'V08 outlet_type matches the subclass',
       COUNT(*)
FROM Outlet o
WHERE (o.outlet_type = 'food truck'
       AND NOT EXISTS (SELECT 1 FROM FoodTruck t WHERE t.outlet_id = o.outlet_id))
   OR (o.outlet_type = 'fixed store'
       AND NOT EXISTS (SELECT 1 FROM FixedStore f WHERE f.outlet_id = o.outlet_id))

UNION ALL
SELECT 'V09 order lines only contain items of the serving outlet',
       COUNT(*)
FROM OrderItem oi
JOIN MenuItem   m  ON m.item_id      = oi.item_id
JOIN SalesOrder so ON so.order_id    = oi.order_id
JOIN Schedule   s  ON s.schedule_id  = so.schedule_id
WHERE m.outlet_id <> s.outlet_id

UNION ALL
SELECT 'V10 orders are placed during their schedule slot',
       COUNT(*)
FROM SalesOrder so
JOIN Schedule s ON s.schedule_id = so.schedule_id
WHERE DATE(so.order_datetime) <> s.service_date
   OR TIME(so.order_datetime) < s.start_time
   OR TIME(so.order_datetime) > s.end_time

UNION ALL
SELECT 'V11 total_amount = sum of lines minus promotion discount',
       COUNT(*)
FROM SalesOrder so
JOIN (SELECT order_id, SUM(line_total) AS gross FROM OrderItem GROUP BY order_id) t
  ON t.order_id = so.order_id
LEFT JOIN Promotion p ON p.promotion_id = so.promotion_id
WHERE ABS(so.total_amount - ROUND(t.gross * (100 - COALESCE(p.discount_pct, 0)) / 100, 2)) > 0.01

UNION ALL
SELECT 'V12 promotion belongs to the outlet and was running on the order date',
       COUNT(*)
FROM SalesOrder so
JOIN Promotion p ON p.promotion_id = so.promotion_id
JOIN Schedule  s ON s.schedule_id  = so.schedule_id
WHERE p.outlet_id <> s.outlet_id
   OR s.service_date NOT BETWEEN p.start_date AND p.end_date

UNION ALL
SELECT 'V13 payment amount equals the order total',
       COUNT(*)
FROM Payment pm
JOIN SalesOrder so ON so.order_id = pm.order_id
WHERE pm.amount <> so.total_amount

UNION ALL
SELECT 'V14 cash payments have no card brand, card/mobile payments have one',
       COUNT(*)
FROM Payment pm
JOIN SalesOrder so ON so.order_id = pm.order_id
WHERE (so.payment_method = 'cash' AND pm.card_brand IS NOT NULL)
   OR (so.payment_method <> 'cash' AND pm.card_brand IS NULL)

UNION ALL
SELECT 'V15 only completed orders have approved payments',
       COUNT(*)
FROM Payment pm
JOIN SalesOrder so ON so.order_id = pm.order_id
WHERE (pm.payment_status = 'approved' AND so.status <> 'completed')
   OR (pm.payment_status = 'refunded' AND so.status <> 'cancelled')

UNION ALL
SELECT 'V16 total_cost = sum of purchase lines',
       COUNT(*)
FROM Purchase p
JOIN (SELECT purchase_id, SUM(line_cost) AS cost FROM PurchaseItem GROUP BY purchase_id) t
  ON t.purchase_id = p.purchase_id
WHERE ABS(p.total_cost - t.cost) > 0.01

UNION ALL
SELECT 'V17 purchase lines match the purchase category',
       COUNT(*)
FROM PurchaseItem pi
JOIN Purchase   p ON p.purchase_id   = pi.purchase_id
JOIN Ingredient i ON i.ingredient_id = pi.ingredient_id
WHERE i.category <> p.category

UNION ALL
SELECT 'V18 vegetarian items contain no meat or seafood',
       COUNT(*)
FROM MenuItem m
JOIN MenuItemIngredient mi ON mi.item_id      = m.item_id
JOIN Ingredient         i  ON i.ingredient_id = mi.ingredient_id
WHERE m.is_vegetarian = TRUE AND i.category = 'meat and seafood'

UNION ALL
SELECT 'V19 reviewers ordered from the outlet they reviewed',
       COUNT(*)
FROM Review r
WHERE NOT EXISTS (SELECT 1
                  FROM SalesOrder so
                  JOIN Schedule s ON s.schedule_id = so.schedule_id
                  WHERE so.customer_id = r.customer_id AND s.outlet_id = r.outlet_id)

UNION ALL
SELECT 'V20 avg_rating equals the average of the outlet''s reviews',
       COUNT(*)
FROM Outlet o
JOIN (SELECT outlet_id, ROUND(AVG(rating), 2) AS r FROM Review GROUP BY outlet_id) t
  ON t.outlet_id = o.outlet_id
WHERE ABS(o.avg_rating - t.r) > 0.01

UNION ALL
SELECT 'V21 day_of_week matches service_date',
       COUNT(*)
FROM Schedule s
WHERE s.day_of_week <> DAYNAME(s.service_date)

UNION ALL
SELECT 'V22 customers registered before ordering',
       COUNT(*)
FROM SalesOrder so
JOIN Customer c ON c.customer_id = so.customer_id
WHERE c.registration_date > DATE(so.order_datetime)

UNION ALL
SELECT 'V23 inactive outlets have no schedule slots after September',
       COUNT(*)
FROM Schedule s
JOIN Outlet o ON o.outlet_id = s.outlet_id
WHERE o.active_status = 'inactive' AND s.service_date > '2026-09-30'

UNION ALL
SELECT 'V24 every menu item has at least one ingredient (madeOf 1..N)',
       COUNT(*)
FROM MenuItem m
WHERE NOT EXISTS (SELECT 1 FROM MenuItemIngredient mi WHERE mi.item_id = m.item_id);
