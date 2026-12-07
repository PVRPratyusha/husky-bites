-- =====================================================================
-- Husky Bites - procedures_demo.sql: demonstrates and tests every
-- stored procedure.
-- Run order: optional, after procedures.sql and validation.sql.
--
-- Part A runs the procedures on real data.
-- Part B places a test order, completes it, cancels it, and then
--        deletes it again, so the database ends exactly as it started.
-- Part C contains calls that SHOULD fail, proving that the business
--        rules are enforced. Run those lines one at a time.
-- =====================================================================

USE husky_bites;

-- =====================================================================
-- Part A: procedures that read or refresh data
-- =====================================================================

-- A1. Refresh the derived attribute avg_rating for one outlet, then all
CALL sp_refresh_outlet_rating(5);
CALL sp_refresh_outlet_rating(NULL);

-- A2. Customer search: open outlets near a point, nearest first
CALL sp_open_outlets_near(42.3390, -71.0900, '2026-11-12 12:30:00', NULL);

-- A3. Same search, but only outlets with at least one peanut-free dish
CALL sp_open_outlets_near(42.3390, -71.0900, '2026-11-12 12:30:00', 'peanut');

-- A4. Vendor dashboard for the whole period (returns 3 result sets)
CALL sp_vendor_report(1, '2026-09-01', '2026-12-10');


-- =====================================================================
-- Part B: the life of one order (place -> complete -> cancel -> clean up)
-- =====================================================================

-- B1. Pick an open slot on the last day and two available items from
--     the outlet serving in that slot
SELECT s.schedule_id, s.outlet_id, s.service_date, s.start_time
  INTO @slot, @slot_outlet, @slot_date, @slot_start
FROM Schedule s
JOIN Outlet o ON o.outlet_id = s.outlet_id
WHERE s.service_date = '2026-12-10' AND o.active_status = 'active'
ORDER BY s.schedule_id
LIMIT 1;

SELECT item_id INTO @item1 FROM MenuItem
WHERE outlet_id = @slot_outlet AND is_available = TRUE
ORDER BY item_id LIMIT 1;

SELECT item_id INTO @item2 FROM MenuItem
WHERE outlet_id = @slot_outlet AND is_available = TRUE
ORDER BY item_id LIMIT 1 OFFSET 1;

SET @when  = TIMESTAMP(@slot_date, ADDTIME(@slot_start, '00:30:00'));
SET @items = JSON_ARRAY(JSON_OBJECT('item_id', @item1, 'quantity', 2),
                        JSON_OBJECT('item_id', @item2, 'quantity', 1));

SELECT @slot AS schedule_id, @when AS order_time, @items AS items;

-- B2. Place the order (customer 1, paying by card, no promotion code)
CALL sp_place_order(1, @slot, @when, 'card', @items, NULL, @new_order);

SELECT @new_order AS new_order_id;
SELECT * FROM SalesOrder WHERE order_id = @new_order;   -- status 'placed'
SELECT * FROM OrderItem  WHERE order_id = @new_order;   -- 2 lines, prices copied

-- B3. Complete it: pay by visa with a $1.50 tip
CALL sp_complete_order(@new_order, 'visa', 1.50);

SELECT status FROM SalesOrder WHERE order_id = @new_order;   -- 'completed'
SELECT * FROM Payment WHERE order_id = @new_order;           -- amount = total

-- B4. Cancel it: the order becomes 'cancelled' and the payment 'refunded'
CALL sp_cancel_order(@new_order);

SELECT so.status AS order_status, p.payment_status
FROM SalesOrder so
JOIN Payment p ON p.order_id = so.order_id
WHERE so.order_id = @new_order;

-- B5. Clean up: deleting the order also deletes its lines and payment
--     (ON DELETE CASCADE), so the data is back to its original state
DELETE FROM SalesOrder WHERE order_id = @new_order;

SELECT COUNT(*) AS orders FROM SalesOrder;                   -- 27300 again
SELECT COUNT(*) AS leftover_lines FROM OrderItem WHERE order_id = @new_order;   -- 0


-- =====================================================================
-- Part C: calls that MUST fail (business rules enforced)
-- Run each CALL on its own (cursor on the line, then Execute statement).
-- Each one shows the error message given after it.
-- Part B must have been run first (it sets @slot, @when, @item1).
-- =====================================================================

-- C1. Item from a different outlet
--     Error: Every item must be available at this outlet, with a quantity above 0
-- CALL sp_place_order(1, @slot, @when, 'card', '[{"item_id": 99999, "quantity": 1}]', NULL, @x);

-- C2. Order time outside the schedule slot
--     Error: Order time is outside the schedule slot
-- CALL sp_place_order(1, @slot, '2026-12-10 23:59:00', 'card', @items, NULL, @x);

-- C3. Promotion code that does not exist for this outlet
--     Error: Promotion code is not valid for this outlet on this date
-- CALL sp_place_order(1, @slot, @when, 'card', @items, 'FAKECODE', @x);

-- C4. Empty order
--     Error: An order needs at least one item
-- CALL sp_place_order(1, @slot, @when, 'card', '[]', NULL, @x);

-- C5. Customer that does not exist
--     Error: Customer does not exist
-- CALL sp_place_order(999999, @slot, @when, 'card', @items, NULL, @x);

-- C6. Completing an order that is already completed (order 1 is completed)
--     Error: Only placed orders can be completed
-- CALL sp_complete_order(1, 'visa', 0);

-- C7. Vendor report with dates in the wrong order
--     Error: From date must not be after to date
-- CALL sp_vendor_report(1, '2026-12-10', '2026-09-01');

-- After any of the Part C calls, confirm nothing was written:
-- SELECT COUNT(*) FROM SalesOrder;     -- still 27300
