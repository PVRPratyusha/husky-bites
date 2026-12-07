-- =====================================================================
-- Husky Bites - practice_sql.sql: SQL practice on the project database
--
-- Topics, one section each:
--   1. INSERT              (single row, several rows, DEFAULT, INSERT...SELECT)
--   2. UNION / UNION ALL
--   3. NOT IN              (and its NULL trap, and NOT EXISTS)
--   4. INNER JOIN          (two tables, several tables, a table joined to itself)
--   5. LEFT JOIN
--   6. RIGHT JOIN
--   7. FULL OUTER JOIN     (MySQL has none: built from LEFT + RIGHT + UNION)
--   8. GROUP BY
--   9. HAVING              (and WHERE vs HAVING)
--  10. Your turn           (exercises; answers at the very end)
--
-- Each example starts with the business question it answers and ends
-- with what to notice. Expected results are for the generated data
-- (seed 6700). Run one statement at a time: cursor in it, then Cmd+Return.
-- Section 1 changes data inside a transaction and undoes it with ROLLBACK,
-- so this file never changes the project data.
-- =====================================================================

USE husky_bites;


-- =====================================================================
-- 1. INSERT
-- INSERT adds rows. List the columns explicitly: the statement then keeps
-- working if columns are added later, and AUTO_INCREMENT columns,
-- DEFAULT columns and generated columns can be left out.
-- =====================================================================

START TRANSACTION;          -- everything until ROLLBACK can be undone

-- 1a. Single row: a new cuisine. cuisine_id is AUTO_INCREMENT, so it is
--     left out and MySQL assigns the next number (16).
INSERT INTO Cuisine (name, description)
VALUES ('Ethiopian', 'Injera, stews and lentils');

SELECT * FROM Cuisine WHERE name = 'Ethiopian';

-- 1b. Several rows in one statement: two new campus locations.
INSERT INTO Location (name, campus_area, latitude, longitude, zone_type)
VALUES ('Quad East Corner', 'East Campus', 42.338500, -71.088200, 'food truck zone'),
       ('Garage B Entrance', 'West Campus', 42.339900, -71.093700, 'parking lot');

SELECT * FROM Location ORDER BY location_id DESC LIMIT 2;

-- 1c. Using a DEFAULT: status is left out, so it gets its default 'active'.
INSERT INTO Vendor (business_name, owner_name, phone, email, license_no, join_date)
VALUES ('Injera House LLC', 'Selam Tesfaye', '617-555-0142',
        'injerahouse@huskybites-vendors.com', 'BOS-FV-2026-9001', '2026-11-15');

SELECT vendor_id, business_name, status FROM Vendor WHERE license_no = 'BOS-FV-2026-9001';

-- 1d. INSERT ... SELECT: one row per row of a query.
--     Business case: every active fixed store runs a finals-week promotion.
--     Expected: 5 rows inserted.
INSERT INTO Promotion (outlet_id, code, description, discount_pct, start_date, end_date)
SELECT outlet_id,
       CONCAT('FINALS', outlet_id),
       'Finals week: 15% off your order',
       15,
       '2026-12-07',
       '2026-12-14'
FROM Outlet
WHERE outlet_type = 'fixed store' AND active_status = 'active';

SELECT * FROM Promotion WHERE code LIKE 'FINALS%';

-- 1e. Undo all of section 1.
ROLLBACK;

SELECT COUNT(*) AS cuisines FROM Cuisine;    -- back to 15

-- 1f. INSERTs the database REJECTS. Run each on its own; each fails.
--     Seeing them fail shows the constraints at work.
-- INSERT INTO Cuisine (name) VALUES ('Mexican');
--     Error 1062: duplicate entry for key 'ak_cuisine_name' (alternative key)
-- INSERT INTO Outlet (vendor_id, cuisine_id, name, outlet_type) VALUES (9999, 1, 'Ghost Truck', 'food truck');
--     Error 1452: foreign key fails, vendor 9999 does not exist (referential integrity)
-- INSERT INTO Review (customer_id, outlet_id, rating, review_date) VALUES (1, 1, 6, '2026-11-15');
--     Error 3819: check constraint 'ck_review_rating' violated (domain constraint)
-- INSERT INTO OrderItem (order_id, line_nr, item_id, quantity, unit_price, line_total) VALUES (1, 9, 1, 1, 5.00, 5.00);
--     Error 3105: line_total is a generated column and cannot be given a value


-- =====================================================================
-- 2. UNION and UNION ALL
-- Stacks the rows of two SELECTs with the same number of columns.
-- UNION removes duplicate rows; UNION ALL keeps them (and is faster).
-- =====================================================================

-- 2a. One contact list of vendors and suppliers, labelled by type.
--     UNION ALL: a vendor and a supplier are never the same row.
--     Expected: 70 rows (40 vendors + 30 suppliers).
SELECT business_name AS name, email AS contact, 'vendor' AS contact_type FROM Vendor
UNION ALL
SELECT name, contact, 'supplier' FROM Supplier
ORDER BY contact_type, name;

-- 2b. UNION vs UNION ALL: customers who wrote a review OR saved a favorite.
--     Expected: UNION 2,062 customers; UNION ALL 3,059 rows.
--     The difference (997) = customers who did both, counted twice by UNION ALL.
SELECT COUNT(*) AS customers_union
FROM (SELECT DISTINCT customer_id FROM Review
      UNION
      SELECT DISTINCT customer_id FROM FavoriteOutlet) t;

SELECT COUNT(*) AS rows_union_all
FROM (SELECT DISTINCT customer_id FROM Review
      UNION ALL
      SELECT DISTINCT customer_id FROM FavoriteOutlet) t;
-- Notice: ORDER BY goes once at the end of the whole UNION, not in each part.


-- =====================================================================
-- 3. NOT IN (and NOT EXISTS)
-- "Rows of A whose value does not appear in B."
-- =====================================================================

-- 3a. Registered customers who have never placed an order.
--     Expected: 23 customers.
SELECT customer_id, name, customer_type, registration_date
FROM Customer
WHERE customer_id NOT IN (SELECT customer_id FROM SalesOrder)
ORDER BY registration_date;

-- 3b. Ingredients no vendor has ever purchased. Expected: 1 row.
SELECT ingredient_id, name, category
FROM Ingredient
WHERE ingredient_id NOT IN (SELECT ingredient_id FROM PurchaseItem);

-- 3c. THE NULL TRAP. Promotions that no order has used.
--     SalesOrder.promotion_id is NULL for most orders. NOT IN compares
--     with every value, and "x <> NULL" is never true, so ONE NULL in the
--     subquery makes NOT IN return NO rows at all.
SELECT code FROM Promotion
WHERE promotion_id NOT IN (SELECT promotion_id FROM SalesOrder);
--     Expected: 0 rows. WRONG: 2 promotions really were never used.

-- 3d. Fix 1: remove the NULLs from the subquery. Expected: 2 rows.
SELECT code FROM Promotion
WHERE promotion_id NOT IN (SELECT promotion_id FROM SalesOrder
                           WHERE promotion_id IS NOT NULL);

-- 3e. Fix 2 (the safer habit): NOT EXISTS. Expected: the same 2 rows.
SELECT p.code, p.start_date, p.end_date
FROM Promotion p
WHERE NOT EXISTS (SELECT 1 FROM SalesOrder so
                  WHERE so.promotion_id = p.promotion_id);
-- Notice: NOT EXISTS is never fooled by NULLs. Use NOT IN only when the
-- subquery's column is NOT NULL (like SalesOrder.customer_id in 3a).


-- =====================================================================
-- 4. INNER JOIN
-- Keeps only rows that have a match on both sides.
-- =====================================================================

-- 4a. Two tables: every menu item with the name of its outlet.
SELECT o.name AS outlet, m.item_name, m.price
FROM MenuItem m
INNER JOIN Outlet o ON o.outlet_id = m.outlet_id
ORDER BY o.name, m.price DESC;

-- 4b. Several tables: the 10 most recent completed orders, with who
--     ordered, from which outlet, and where.
SELECT so.order_id, so.order_datetime, c.name AS customer,
       o.name AS outlet, l.name AS location, so.total_amount
FROM SalesOrder so
INNER JOIN Customer c ON c.customer_id = so.customer_id
INNER JOIN Schedule s ON s.schedule_id = so.schedule_id
INNER JOIN Outlet   o ON o.outlet_id   = s.outlet_id
INNER JOIN Location l ON l.location_id = s.location_id
WHERE so.status = 'completed'
ORDER BY so.order_datetime DESC
LIMIT 10;

-- 4c. The same table twice (self join): customer 195's friends.
--     Customer is joined twice under two aliases, once per side of the
--     friendship. Expected: 7 friendships.
SELECT c1.name AS customer_1, c2.name AS customer_2, f.since_date
FROM Friendship f
INNER JOIN Customer c1 ON c1.customer_id = f.customer_id_1
INNER JOIN Customer c2 ON c2.customer_id = f.customer_id_2
WHERE f.customer_id_1 = 195 OR f.customer_id_2 = 195;
-- Notice: JOIN alone means INNER JOIN. Rows without a match disappear,
-- which is right here, but wrong whenever you need "including zero".


-- =====================================================================
-- 5. LEFT JOIN (LEFT OUTER JOIN)
-- Keeps every row of the LEFT table; where the right table has no match,
-- its columns are NULL.
-- =====================================================================

-- 5a. Completed orders per customer, INCLUDING customers with zero.
--     With an INNER JOIN, the customers with no orders would vanish.
--     Expected: 2,500 rows; the first ones show 0.
SELECT c.customer_id, c.name, COUNT(so.order_id) AS completed_orders
FROM Customer c
LEFT JOIN SalesOrder so
       ON so.customer_id = c.customer_id
      AND so.status = 'completed'
GROUP BY c.customer_id, c.name
ORDER BY completed_orders, c.customer_id;
-- Notice: COUNT(so.order_id) counts only non-NULL values, so customers
-- with no match get 0. COUNT(*) would wrongly give them 1.

-- 5b. LEFT JOIN + IS NULL = "rows with no match": outlets that have never
--     run a promotion. Expected: 18 outlets.
SELECT o.outlet_id, o.name, o.outlet_type
FROM Outlet o
LEFT JOIN Promotion p ON p.outlet_id = o.outlet_id
WHERE p.promotion_id IS NULL;

-- 5c. THE WHERE TRAP. A condition on the right table in WHERE removes the
--     NULL rows again, turning the LEFT JOIN back into an INNER JOIN.
SELECT COUNT(DISTINCT c.customer_id) AS customers
FROM Customer c
LEFT JOIN SalesOrder so ON so.customer_id = c.customer_id
WHERE so.status = 'completed';
--     Expected: 2,471 customers, not 2,500: the WHERE dropped the 29
--     customers with no completed order. In 5a the condition sits in ON,
--     so every customer stays.


-- =====================================================================
-- 6. RIGHT JOIN (RIGHT OUTER JOIN)
-- The mirror image: keeps every row of the RIGHT table.
-- =====================================================================

-- 6a. Example 5b written as a RIGHT JOIN: the same 18 outlets.
SELECT o.outlet_id, o.name, o.outlet_type
FROM Promotion p
RIGHT JOIN Outlet o ON o.outlet_id = p.outlet_id
WHERE p.promotion_id IS NULL;

-- 6b. Every location with its number of campus events, including
--     locations that host none. Expected: 25 rows; 11 locations show 0.
SELECT l.name AS location, COUNT(e.event_id) AS events
FROM CampusEvent e
RIGHT JOIN Location l ON l.location_id = e.location_id
GROUP BY l.location_id, l.name
ORDER BY events DESC, l.name;
-- Notice: A RIGHT JOIN B is the same as B LEFT JOIN A. Most people write
-- LEFT JOINs (the table you keep comes first), but you should be able to
-- read both.


-- =====================================================================
-- 7. FULL OUTER JOIN
-- Keeps every row of BOTH tables. MySQL has no FULL OUTER JOIN, so it is
-- built as: LEFT JOIN  UNION  RIGHT JOIN.
-- =====================================================================

-- 7a. Locations that host campus events, a fixed store, or both.
--     Expected: 16 locations: 3 with both, 11 events only, 2 store only.
WITH event_locs AS (
    SELECT DISTINCT location_id FROM CampusEvent
),
store_locs AS (
    SELECT DISTINCT s.location_id
    FROM Schedule s
    JOIN FixedStore fs ON fs.outlet_id = s.outlet_id
),
combined AS (
    SELECT e.location_id AS event_loc, st.location_id AS store_loc
    FROM event_locs e LEFT JOIN store_locs st ON st.location_id = e.location_id
    UNION
    SELECT e.location_id, st.location_id
    FROM event_locs e RIGHT JOIN store_locs st ON st.location_id = e.location_id
)
SELECT l.name AS location,
       CASE WHEN event_loc IS NOT NULL AND store_loc IS NOT NULL THEN 'events and a fixed store'
            WHEN event_loc IS NOT NULL THEN 'events only'
            ELSE 'fixed store only'
       END AS category
FROM combined c
JOIN Location l ON l.location_id = COALESCE(c.event_loc, c.store_loc)
ORDER BY category, l.name;
-- Notice: UNION (not UNION ALL) removes the matched rows that appear in
-- both halves. COALESCE picks whichever side is not NULL.


-- =====================================================================
-- 8. GROUP BY
-- Collapses rows into one row per group and computes aggregates
-- (COUNT, SUM, AVG, MIN, MAX) per group.
-- =====================================================================

-- 8a. Revenue by cuisine, highest first.
SELECT cu.name AS cuisine,
       COUNT(DISTINCT so.order_id) AS orders,
       SUM(oi.line_total)          AS revenue
FROM OrderItem oi
JOIN SalesOrder so ON so.order_id   = oi.order_id
JOIN MenuItem   m  ON m.item_id     = oi.item_id
JOIN Outlet     o  ON o.outlet_id   = m.outlet_id
JOIN Cuisine    cu ON cu.cuisine_id = o.cuisine_id
WHERE so.status = 'completed'
GROUP BY cu.cuisine_id, cu.name
ORDER BY revenue DESC;

-- 8b. Two grouping columns: orders by outlet type AND payment method.
--     Expected: 6 rows (2 outlet types x 3 payment methods).
SELECT o.outlet_type, so.payment_method, COUNT(*) AS orders
FROM SalesOrder so
JOIN Schedule s ON s.schedule_id = so.schedule_id
JOIN Outlet   o ON o.outlet_id   = s.outlet_id
GROUP BY o.outlet_type, so.payment_method
ORDER BY o.outlet_type, orders DESC;

-- 8c. Several aggregates at once, per customer type.
SELECT c.customer_type,
       COUNT(*)                     AS orders,
       ROUND(AVG(so.total_amount), 2) AS avg_order,
       MIN(so.total_amount)         AS smallest_order,
       MAX(so.total_amount)         AS largest_order
FROM SalesOrder so
JOIN Customer c ON c.customer_id = so.customer_id
WHERE so.status = 'completed'
GROUP BY c.customer_type;
-- Notice: every column in SELECT is either in GROUP BY or inside an
-- aggregate. MySQL's ONLY_FULL_GROUP_BY mode rejects anything else
-- (error 1055), because the value would be ambiguous.


-- =====================================================================
-- 9. HAVING (and WHERE vs HAVING)
-- WHERE filters ROWS before grouping; HAVING filters GROUPS after it,
-- so HAVING can use aggregates and WHERE cannot.
-- =====================================================================

-- 9a. Loyal customers: at least 20 completed orders. Expected: 98 customers.
SELECT c.customer_id, c.name, COUNT(*) AS completed_orders
FROM Customer c
JOIN SalesOrder so ON so.customer_id = c.customer_id
WHERE so.status = 'completed'
GROUP BY c.customer_id, c.name
HAVING COUNT(*) >= 20
ORDER BY completed_orders DESC;

-- 9b. Two conditions on groups: outlets with at least 30 reviews and an
--     average rating below 3. Expected: 12 outlets.
SELECT o.name AS outlet, COUNT(*) AS reviews, ROUND(AVG(r.rating), 2) AS avg_rating
FROM Review r
JOIN Outlet o ON o.outlet_id = r.outlet_id
GROUP BY o.outlet_id, o.name
HAVING COUNT(*) >= 30 AND AVG(r.rating) < 3
ORDER BY avg_rating;

-- 9c. WHERE and HAVING together: departments whose STUDENTS (WHERE, a row
--     condition) spent more than $25,000 (HAVING, a group condition).
--     Expected: 1 department (Business).
SELECT c.department, SUM(so.total_amount) AS student_spending
FROM Customer c
JOIN SalesOrder so ON so.customer_id = c.customer_id
WHERE c.customer_type = 'student'
  AND so.status = 'completed'
GROUP BY c.department
HAVING SUM(so.total_amount) > 25000
ORDER BY student_spending DESC;
-- Notice: "WHERE SUM(...) > 25000" is an error (error 1111): when WHERE
-- runs, the groups do not exist yet.


-- =====================================================================
-- 10. YOUR TURN
-- Write each query yourself, then compare with the answers below.
-- =====================================================================
-- E1 (INSERT): inside a transaction, add a new menu item 'Veggie Wrap'
--     ($8.50, entree, vegetarian) to outlet 1, check it, then ROLLBACK.
-- E2 (UNION): one list of every date with activity: order dates and
--     purchase dates, each date once, newest first.
-- E3 (NOT IN / NOT EXISTS): suppliers that have never supplied the
--     vendor 'Street Oven LLC'.
-- E4 (INNER JOIN): each review's rating with the customer's name, the
--     outlet's name and the cuisine; 10 most recent reviews.
-- E5 (LEFT JOIN): every food truck with its number of schedule slots in
--     November 2026, including trucks with none.
-- E6 (GROUP BY + HAVING): days of the week with more than 3,000 orders.


-- =====================================================================
-- Answers
-- =====================================================================

-- E1
-- START TRANSACTION;
-- INSERT INTO MenuItem (outlet_id, item_name, category, price, is_vegetarian)
-- VALUES (1, 'Veggie Wrap', 'entree', 8.50, TRUE);
-- SELECT * FROM MenuItem WHERE outlet_id = 1 AND item_name = 'Veggie Wrap';
-- ROLLBACK;

-- E2
-- SELECT DATE(order_datetime) AS activity_date FROM SalesOrder
-- UNION
-- SELECT purchase_date FROM Purchase
-- ORDER BY activity_date DESC;

-- E3
-- SELECT sp.name FROM Supplier sp
-- WHERE NOT EXISTS (SELECT 1 FROM Purchase p
--                   JOIN Vendor v ON v.vendor_id = p.vendor_id
--                   WHERE p.supplier_id = sp.supplier_id
--                     AND v.business_name = 'Street Oven LLC');

-- E4
-- SELECT r.review_date, r.rating, c.name AS customer, o.name AS outlet, cu.name AS cuisine
-- FROM Review r
-- JOIN Customer c  ON c.customer_id = r.customer_id
-- JOIN Outlet   o  ON o.outlet_id   = r.outlet_id
-- JOIN Cuisine  cu ON cu.cuisine_id = o.cuisine_id
-- ORDER BY r.review_date DESC, r.review_id DESC
-- LIMIT 10;

-- E5
-- SELECT o.name AS truck, COUNT(s.schedule_id) AS november_slots
-- FROM Outlet o
-- JOIN FoodTruck ft ON ft.outlet_id = o.outlet_id
-- LEFT JOIN Schedule s
--        ON s.outlet_id = o.outlet_id
--       AND s.service_date BETWEEN '2026-11-01' AND '2026-11-30'
-- GROUP BY o.outlet_id, o.name
-- ORDER BY november_slots;

-- E6
-- SELECT s.day_of_week, COUNT(*) AS orders
-- FROM SalesOrder so
-- JOIN Schedule s ON s.schedule_id = so.schedule_id
-- GROUP BY s.day_of_week
-- HAVING COUNT(*) > 3000
-- ORDER BY orders DESC;
