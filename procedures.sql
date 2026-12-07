-- =====================================================================
-- Husky Bites - procedures.sql: stored procedures (MySQL 8.0 or later)
-- Run order: 4 (after schema.sql, data.sql and views.sql)
--
-- A stored procedure is a named program stored in the database. It can
-- take parameters, run several statements, make decisions, use
-- transactions and return results.
--
--   sp_refresh_outlet_rating   maintain the derived attribute avg_rating
--   sp_place_order             create an order with its lines (transaction)
--   sp_complete_order          complete an order and record its payment
--   sp_cancel_order            cancel an order and refund its payment
--   sp_open_outlets_near       customer search: open, nearby, allergy-safe
--   sp_vendor_report           vendor dashboard for a date range
--
-- DELIMITER: a procedure body contains semicolons. DELIMITER $$ tells the
-- client that a statement now ends at $$, so the whole procedure is sent
-- to MySQL as one statement. DELIMITER ; switches back at the end.
--
-- Error handling: business rules are checked with SIGNAL SQLSTATE '45000',
-- which raises an error with a clear message. Procedures that change data
-- use a transaction and an EXIT HANDLER that rolls back on any error, so
-- an order is never left half written.
-- =====================================================================

USE husky_bites;

DROP PROCEDURE IF EXISTS sp_refresh_outlet_rating;
DROP PROCEDURE IF EXISTS sp_place_order;
DROP PROCEDURE IF EXISTS sp_complete_order;
DROP PROCEDURE IF EXISTS sp_cancel_order;
DROP PROCEDURE IF EXISTS sp_open_outlets_near;
DROP PROCEDURE IF EXISTS sp_vendor_report;

DELIMITER $$

-- ---------------------------------------------------------------------
-- 1. sp_refresh_outlet_rating(outlet_id)
--    avg_rating is a derived attribute "maintained by the application"
--    (logical model, decision c). This procedure is that maintenance.
--    Pass an outlet_id to refresh one outlet, or NULL to refresh all.
--    CALL sp_refresh_outlet_rating(5);
--    CALL sp_refresh_outlet_rating(NULL);
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_refresh_outlet_rating(IN p_outlet_id INT)
BEGIN
    IF p_outlet_id IS NULL THEN
        UPDATE Outlet
        SET avg_rating = (SELECT ROUND(AVG(r.rating), 2)
                          FROM Review r WHERE r.outlet_id = Outlet.outlet_id)
        WHERE outlet_id > 0;          -- key condition, allowed in safe update mode
    ELSE
        IF NOT EXISTS (SELECT 1 FROM Outlet WHERE outlet_id = p_outlet_id) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Outlet does not exist';
        END IF;
        UPDATE Outlet
        SET avg_rating = (SELECT ROUND(AVG(r.rating), 2)
                          FROM Review r WHERE r.outlet_id = p_outlet_id)
        WHERE outlet_id = p_outlet_id;
    END IF;
END $$


-- ---------------------------------------------------------------------
-- 2. sp_place_order(customer, schedule slot, order time, payment method,
--                   items as JSON, promotion code or NULL, OUT order_id)
--    Creates a SalesOrder and its OrderItems in one transaction, and
--    enforces the cross-table rules that constraints cannot:
--      - the outlet is active and the order time is inside the slot
--      - every item belongs to the serving outlet and is available
--      - a promotion code belongs to that outlet and is running that day
--    unit_price is copied from the current menu price (price history),
--    and total_amount = sum of lines minus the promotion discount.
--
--    Items format: '[{"item_id": 12, "quantity": 2}, {"item_id": 15, "quantity": 1}]'
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_place_order(
    IN  p_customer_id     INT,
    IN  p_schedule_id     INT,
    IN  p_order_datetime  DATETIME,
    IN  p_payment_method  VARCHAR(10),
    IN  p_items           JSON,
    IN  p_promo_code      VARCHAR(20),
    OUT p_order_id        INT)
BEGIN
    DECLARE v_outlet_id     INT;
    DECLARE v_service_date  DATE;
    DECLARE v_start         TIME;
    DECLARE v_end           TIME;
    DECLARE v_active        VARCHAR(10);
    DECLARE v_promo_id      INT DEFAULT NULL;
    DECLARE v_discount      INT DEFAULT 0;
    DECLARE v_bad_items     INT DEFAULT 0;
    DECLARE v_gross         DECIMAL(10,2);

    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;                     -- pass the original error to the caller
    END;

    SET p_order_id = NULL;

    -- the customer must exist
    IF NOT EXISTS (SELECT 1 FROM Customer WHERE customer_id = p_customer_id) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Customer does not exist';
    END IF;

    -- the schedule slot must exist and its outlet must be active
    SELECT s.outlet_id, s.service_date, s.start_time, s.end_time, o.active_status
      INTO v_outlet_id, v_service_date, v_start, v_end, v_active
    FROM Schedule s
    JOIN Outlet o ON o.outlet_id = s.outlet_id
    WHERE s.schedule_id = p_schedule_id;

    IF v_outlet_id IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Schedule slot does not exist';
    END IF;
    IF v_active <> 'active' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Outlet is not active';
    END IF;

    -- the order must be placed during the slot
    IF DATE(p_order_datetime) <> v_service_date
       OR TIME(p_order_datetime) NOT BETWEEN v_start AND v_end THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Order time is outside the schedule slot';
    END IF;

    IF p_payment_method NOT IN ('cash', 'card', 'mobile') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Payment method must be cash, card or mobile';
    END IF;

    -- at least one item, each from this outlet, available, with quantity > 0
    IF p_items IS NULL OR JSON_LENGTH(p_items) = 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'An order needs at least one item';
    END IF;

    SELECT COUNT(*) INTO v_bad_items
    FROM JSON_TABLE(p_items, '$[*]' COLUMNS (
             item_id  INT PATH '$.item_id',
             quantity INT PATH '$.quantity')) j
    LEFT JOIN MenuItem m
           ON m.item_id = j.item_id
          AND m.outlet_id = v_outlet_id
          AND m.is_available = TRUE
    WHERE m.item_id IS NULL OR j.quantity IS NULL OR j.quantity <= 0;

    IF v_bad_items > 0 THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Every item must be available at this outlet, with a quantity above 0';
    END IF;

    -- an optional promotion code must belong to this outlet and be running
    IF p_promo_code IS NOT NULL THEN
        SELECT promotion_id, discount_pct INTO v_promo_id, v_discount
        FROM Promotion
        WHERE code = p_promo_code
          AND outlet_id = v_outlet_id
          AND v_service_date BETWEEN start_date AND end_date;

        IF v_promo_id IS NULL THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'Promotion code is not valid for this outlet on this date';
        END IF;
    END IF;

    -- all checks passed: write the order and its lines together
    START TRANSACTION;

    INSERT INTO SalesOrder (customer_id, schedule_id, promotion_id, order_datetime,
                            payment_method, status, total_amount)
    VALUES (p_customer_id, p_schedule_id, v_promo_id, p_order_datetime,
            p_payment_method, 'placed', 0);

    SET p_order_id = LAST_INSERT_ID();

    INSERT INTO OrderItem (order_id, line_nr, item_id, quantity, unit_price)
    SELECT p_order_id, j.line_nr, j.item_id, j.quantity, m.price
    FROM JSON_TABLE(p_items, '$[*]' COLUMNS (
             line_nr  FOR ORDINALITY,              -- 1, 2, 3 ... = partial key
             item_id  INT PATH '$.item_id',
             quantity INT PATH '$.quantity')) j
    JOIN MenuItem m ON m.item_id = j.item_id;

    SELECT SUM(line_total) INTO v_gross FROM OrderItem WHERE order_id = p_order_id;

    UPDATE SalesOrder
    SET total_amount = ROUND(v_gross * (100 - v_discount) / 100, 2)
    WHERE order_id = p_order_id;

    COMMIT;
END $$


-- ---------------------------------------------------------------------
-- 3. sp_complete_order(order_id, card brand or NULL, tip)
--    Marks a placed order as completed and records its Payment (the 1:1
--    relationship), with amount = order total.
--    Card brand: NULL for cash; visa/mastercard/amex/discover otherwise.
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_complete_order(
    IN p_order_id    INT,
    IN p_card_brand  VARCHAR(12),
    IN p_tip         DECIMAL(6,2))
BEGIN
    DECLARE v_status  VARCHAR(10);
    DECLARE v_method  VARCHAR(10);
    DECLARE v_total   DECIMAL(8,2);

    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    SELECT status, payment_method, total_amount
      INTO v_status, v_method, v_total
    FROM SalesOrder
    WHERE order_id = p_order_id;

    IF v_status IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Order does not exist';
    END IF;
    IF v_status <> 'placed' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Only placed orders can be completed';
    END IF;
    IF v_method = 'cash' AND p_card_brand IS NOT NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Cash payments have no card brand';
    END IF;
    IF v_method <> 'cash' AND p_card_brand IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Card and mobile payments need a card brand';
    END IF;
    IF COALESCE(p_tip, 0) < 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Tip cannot be negative';
    END IF;

    START TRANSACTION;

    UPDATE SalesOrder SET status = 'completed' WHERE order_id = p_order_id;

    INSERT INTO Payment (order_id, amount, tip_amount, card_brand,
                         transaction_ref, paid_at, payment_status)
    VALUES (p_order_id, v_total, COALESCE(p_tip, 0), p_card_brand,
            CONCAT('TXN', LPAD(p_order_id, 8, '0')), NOW(), 'approved');

    COMMIT;
END $$


-- ---------------------------------------------------------------------
-- 4. sp_cancel_order(order_id)
--    A placed order is simply cancelled. A completed order is cancelled
--    and its payment is refunded (approved <-> completed, refunded <->
--    cancelled, as checked by validation V15). Rows are kept, not
--    deleted, so the history stays available for analysis.
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_cancel_order(IN p_order_id INT)
BEGIN
    DECLARE v_status VARCHAR(10);

    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    SELECT status INTO v_status FROM SalesOrder WHERE order_id = p_order_id;

    IF v_status IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Order does not exist';
    END IF;
    IF v_status = 'cancelled' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Order is already cancelled';
    END IF;

    START TRANSACTION;

    UPDATE SalesOrder SET status = 'cancelled' WHERE order_id = p_order_id;

    IF v_status = 'completed' THEN
        UPDATE Payment SET payment_status = 'refunded' WHERE order_id = p_order_id;
    END IF;

    COMMIT;
END $$


-- ---------------------------------------------------------------------
-- 5. sp_open_outlets_near(latitude, longitude, date and time, allergen)
--    The customer question from the proposal: which outlets are open
--    now, nearest first, then best rated. With an allergen (for example
--    'peanut'), only outlets with at least one safe, available dish are
--    shown; pass NULL for no allergy filter.
--    CALL sp_open_outlets_near(42.3390, -71.0900, '2026-11-12 12:30:00', NULL);
--    CALL sp_open_outlets_near(42.3390, -71.0900, '2026-11-12 12:30:00', 'peanut');
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_open_outlets_near(
    IN p_lat       DECIMAL(9,6),
    IN p_lon       DECIMAL(9,6),
    IN p_when      DATETIME,
    IN p_allergen  VARCHAR(10))
BEGIN
    SELECT *
    FROM (
        SELECT o.name        AS outlet,
               c.name        AS cuisine,
               o.outlet_type,
               l.name        AS location,
               s.start_time,
               s.end_time,
               o.avg_rating,
               ROUND(ST_Distance_Sphere(POINT(l.longitude, l.latitude),
                                        POINT(p_lon, p_lat))) AS distance_m,
               (SELECT COUNT(*)
                FROM MenuItem m
                WHERE m.outlet_id = o.outlet_id
                  AND m.is_available = TRUE
                  AND (p_allergen IS NULL OR NOT EXISTS (
                        SELECT 1
                        FROM MenuItemIngredient mi
                        JOIN Ingredient i ON i.ingredient_id = mi.ingredient_id
                        WHERE mi.item_id = m.item_id AND i.allergen = p_allergen))
               ) AS safe_dishes
        FROM Schedule s
        JOIN Outlet   o ON o.outlet_id   = s.outlet_id
        JOIN Cuisine  c ON c.cuisine_id  = o.cuisine_id
        JOIN Location l ON l.location_id = s.location_id
        WHERE s.service_date = DATE(p_when)
          AND TIME(p_when) BETWEEN s.start_time AND s.end_time
          AND o.active_status = 'active'
    ) open_now
    WHERE safe_dishes > 0
    ORDER BY distance_m, avg_rating DESC;
END $$


-- ---------------------------------------------------------------------
-- 6. sp_vendor_report(vendor_id, from date, to date)
--    The vendor dashboard from the proposal. Returns three result sets:
--      1. summary: revenue, supply cost, profit and margin
--      2. revenue per outlet
--      3. top 5 menu items by revenue
--    CALL sp_vendor_report(1, '2026-09-01', '2026-12-10');
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_vendor_report(
    IN p_vendor_id  INT,
    IN p_from       DATE,
    IN p_to         DATE)
BEGIN
    DECLARE v_revenue  DECIMAL(12,2) DEFAULT 0;
    DECLARE v_orders   INT DEFAULT 0;
    DECLARE v_cost     DECIMAL(12,2) DEFAULT 0;

    IF NOT EXISTS (SELECT 1 FROM Vendor WHERE vendor_id = p_vendor_id) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Vendor does not exist';
    END IF;
    IF p_from > p_to THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'From date must not be after to date';
    END IF;

    SELECT COUNT(*), COALESCE(SUM(so.total_amount), 0)
      INTO v_orders, v_revenue
    FROM SalesOrder so
    JOIN Schedule s ON s.schedule_id = so.schedule_id
    JOIN Outlet   o ON o.outlet_id   = s.outlet_id
    WHERE o.vendor_id = p_vendor_id
      AND so.status = 'completed'
      AND s.service_date BETWEEN p_from AND p_to;

    SELECT COALESCE(SUM(total_cost), 0) INTO v_cost
    FROM Purchase
    WHERE vendor_id = p_vendor_id
      AND purchase_date BETWEEN p_from AND p_to;

    -- result set 1: summary
    SELECT v.business_name,
           p_from                      AS period_from,
           p_to                        AS period_to,
           v_orders                    AS completed_orders,
           v_revenue                   AS revenue,
           v_cost                      AS supply_cost,
           v_revenue - v_cost          AS profit,
           ROUND(100 * (v_revenue - v_cost) / NULLIF(v_revenue, 0), 1) AS margin_pct
    FROM Vendor v
    WHERE v.vendor_id = p_vendor_id;

    -- result set 2: revenue per outlet
    SELECT o.name AS outlet,
           o.outlet_type,
           COUNT(so.order_id)                 AS completed_orders,
           COALESCE(SUM(so.total_amount), 0)  AS revenue
    FROM Outlet o
    LEFT JOIN Schedule s
           ON s.outlet_id = o.outlet_id
          AND s.service_date BETWEEN p_from AND p_to
    LEFT JOIN SalesOrder so
           ON so.schedule_id = s.schedule_id
          AND so.status = 'completed'
    WHERE o.vendor_id = p_vendor_id
    GROUP BY o.outlet_id, o.name, o.outlet_type
    ORDER BY revenue DESC;

    -- result set 3: top 5 menu items by revenue
    SELECT m.item_name,
           o.name              AS outlet,
           SUM(oi.quantity)    AS units_sold,
           SUM(oi.line_total)  AS revenue
    FROM OrderItem oi
    JOIN SalesOrder so ON so.order_id    = oi.order_id
    JOIN Schedule   s  ON s.schedule_id  = so.schedule_id
    JOIN MenuItem   m  ON m.item_id      = oi.item_id
    JOIN Outlet     o  ON o.outlet_id    = m.outlet_id
    WHERE o.vendor_id = p_vendor_id
      AND so.status = 'completed'
      AND s.service_date BETWEEN p_from AND p_to
    GROUP BY m.item_id, m.item_name, o.name
    ORDER BY revenue DESC
    LIMIT 5;
END $$

DELIMITER ;
