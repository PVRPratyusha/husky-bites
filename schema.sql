-- =====================================================================
-- Husky Bites - Physical model (MySQL 8.0.16 or later)
-- schema.sql: database and table creation (22 tables)
-- Run order: 1 (rebuilds the database from scratch)
--
-- 12 tables from the Milestone 3 logical model, plus 10 tables from the
-- model extension (see logical_model_addendum.md):
--   FoodTruck, FixedStore        specialization of Outlet (disjoint, total)
--   Payment                      1:1 with SalesOrder
--   Ingredient                   allergens and food cost
--   MenuItemIngredient           M:N MenuItem - Ingredient (recipes)
--   PurchaseItem                 weak entity of Purchase (purchase lines)
--   Friendship                   unary M:N Customer - Customer
--   FavoriteOutlet               M:N Customer - Outlet
--   CampusEvent                  events held at a Location
--   Promotion                    discounts run by an Outlet
-- Naming: tables in PascalCase, columns in snake_case,
--         constraints prefixed pk_, ak_, fk_, ck_.
-- =====================================================================

DROP DATABASE IF EXISTS husky_bites;
CREATE DATABASE husky_bites CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE husky_bites;

-- =====================================================================
-- 1. Independent relations (no foreign keys)
-- =====================================================================

CREATE TABLE Vendor (
    vendor_id      INT           NOT NULL AUTO_INCREMENT,
    business_name  VARCHAR(100)  NOT NULL,
    owner_name     VARCHAR(100)  NOT NULL,
    phone          VARCHAR(20)   NOT NULL,
    email          VARCHAR(100)  NOT NULL,
    license_no     VARCHAR(20)   NOT NULL,
    join_date      DATE          NOT NULL,
    status         VARCHAR(10)   NOT NULL DEFAULT 'active',
    CONSTRAINT pk_vendor PRIMARY KEY (vendor_id),
    CONSTRAINT ak_vendor_email UNIQUE (email),
    CONSTRAINT ak_vendor_license UNIQUE (license_no),
    CONSTRAINT ck_vendor_status CHECK (status IN ('active', 'inactive', 'suspended'))
);

CREATE TABLE Cuisine (
    cuisine_id   INT           NOT NULL AUTO_INCREMENT,
    name         VARCHAR(50)   NOT NULL,
    description  VARCHAR(255)  NULL,
    CONSTRAINT pk_cuisine PRIMARY KEY (cuisine_id),
    CONSTRAINT ak_cuisine_name UNIQUE (name)
);

CREATE TABLE Location (
    location_id  INT           NOT NULL AUTO_INCREMENT,
    name         VARCHAR(100)  NOT NULL,
    campus_area  VARCHAR(50)   NOT NULL,
    latitude     DECIMAL(9,6)  NOT NULL,
    longitude    DECIMAL(9,6)  NOT NULL,
    zone_type    VARCHAR(30)   NOT NULL,
    CONSTRAINT pk_location PRIMARY KEY (location_id),
    CONSTRAINT ck_location_lat CHECK (latitude BETWEEN -90 AND 90),
    CONSTRAINT ck_location_lon CHECK (longitude BETWEEN -180 AND 180)
);

CREATE TABLE Customer (
    customer_id        INT           NOT NULL AUTO_INCREMENT,
    name               VARCHAR(100)  NOT NULL,
    customer_type      VARCHAR(10)   NOT NULL,
    email              VARCHAR(100)  NOT NULL,
    department         VARCHAR(50)   NOT NULL,
    registration_date  DATE          NOT NULL,
    CONSTRAINT pk_customer PRIMARY KEY (customer_id),
    CONSTRAINT ak_customer_email UNIQUE (email),
    CONSTRAINT ck_customer_type CHECK (customer_type IN ('student', 'professor', 'staff'))
);

CREATE TABLE Supplier (
    supplier_id    INT           NOT NULL AUTO_INCREMENT,
    name           VARCHAR(100)  NOT NULL,
    supplier_type  VARCHAR(30)   NOT NULL,
    region         VARCHAR(50)   NOT NULL,
    contact        VARCHAR(100)  NOT NULL,
    CONSTRAINT pk_supplier PRIMARY KEY (supplier_id)
);

-- Extension: ingredients with food cost and allergen information
CREATE TABLE Ingredient (
    ingredient_id  INT           NOT NULL AUTO_INCREMENT,
    name           VARCHAR(50)   NOT NULL,
    category       VARCHAR(20)   NOT NULL,
    unit           VARCHAR(6)    NOT NULL,
    cost_per_unit  DECIMAL(7,2)  NOT NULL,
    allergen       VARCHAR(10)   NULL,            -- NULL = not an allergen
    CONSTRAINT pk_ingredient PRIMARY KEY (ingredient_id),
    CONSTRAINT ak_ingredient_name UNIQUE (name),
    CONSTRAINT ck_ingredient_category CHECK (category IN
        ('produce', 'meat and seafood', 'dairy and eggs', 'bakery',
         'dry goods', 'spices and sauces', 'beverages')),
    CONSTRAINT ck_ingredient_unit CHECK (unit IN ('kg', 'liter', 'unit')),
    CONSTRAINT ck_ingredient_cost CHECK (cost_per_unit > 0),
    CONSTRAINT ck_ingredient_allergen CHECK (allergen IN
        ('dairy', 'egg', 'gluten', 'peanut', 'tree nut', 'soy', 'sesame', 'fish', 'shellfish'))
);

-- =====================================================================
-- 2. Outlet and its specialization (superclass + subclass relations)
-- =====================================================================

CREATE TABLE Outlet (
    outlet_id      INT           NOT NULL AUTO_INCREMENT,
    vendor_id      INT           NOT NULL,
    cuisine_id     INT           NOT NULL,
    name           VARCHAR(100)  NOT NULL,
    outlet_type    VARCHAR(15)   NOT NULL,        -- discriminator of the specialization
    avg_rating     DECIMAL(3,2)  NULL,            -- derived; NULL until first review
    active_status  VARCHAR(10)   NOT NULL DEFAULT 'active',
    CONSTRAINT pk_outlet PRIMARY KEY (outlet_id),
    CONSTRAINT fk_outlet_vendor FOREIGN KEY (vendor_id)
        REFERENCES Vendor (vendor_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_outlet_cuisine FOREIGN KEY (cuisine_id)
        REFERENCES Cuisine (cuisine_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT ck_outlet_type CHECK (outlet_type IN ('food truck', 'fixed store')),
    CONSTRAINT ck_outlet_rating CHECK (avg_rating BETWEEN 1 AND 5),
    CONSTRAINT ck_outlet_status CHECK (active_status IN ('active', 'inactive'))
);

-- Extension: subclass FoodTruck (PK is also FK to the superclass)
CREATE TABLE FoodTruck (
    outlet_id            INT           NOT NULL,
    plate_no             VARCHAR(15)   NOT NULL,
    truck_length_ft      TINYINT       NOT NULL,
    max_orders_per_hour  SMALLINT      NOT NULL,
    CONSTRAINT pk_foodtruck PRIMARY KEY (outlet_id),
    CONSTRAINT ak_foodtruck_plate UNIQUE (plate_no),
    CONSTRAINT fk_foodtruck_outlet FOREIGN KEY (outlet_id)
        REFERENCES Outlet (outlet_id) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT ck_foodtruck_length CHECK (truck_length_ft BETWEEN 10 AND 40),
    CONSTRAINT ck_foodtruck_capacity CHECK (max_orders_per_hour > 0)
);

-- Extension: subclass FixedStore
CREATE TABLE FixedStore (
    outlet_id         INT           NOT NULL,
    building_name     VARCHAR(100)  NOT NULL,
    unit_no           VARCHAR(10)   NOT NULL,
    seating_capacity  SMALLINT      NOT NULL,
    square_feet       INT           NOT NULL,
    CONSTRAINT pk_fixedstore PRIMARY KEY (outlet_id),
    CONSTRAINT fk_fixedstore_outlet FOREIGN KEY (outlet_id)
        REFERENCES Outlet (outlet_id) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT ck_fixedstore_seats CHECK (seating_capacity >= 0),
    CONSTRAINT ck_fixedstore_area CHECK (square_feet > 0)
);

-- =====================================================================
-- 3. Menus and recipes
-- =====================================================================

CREATE TABLE MenuItem (
    item_id        INT           NOT NULL AUTO_INCREMENT,
    outlet_id      INT           NOT NULL,
    item_name      VARCHAR(100)  NOT NULL,
    category       VARCHAR(20)   NOT NULL,
    price          DECIMAL(6,2)  NOT NULL,
    is_vegetarian  BOOLEAN       NOT NULL DEFAULT FALSE,
    is_available   BOOLEAN       NOT NULL DEFAULT TRUE,
    CONSTRAINT pk_menuitem PRIMARY KEY (item_id),
    CONSTRAINT fk_menuitem_outlet FOREIGN KEY (outlet_id)
        REFERENCES Outlet (outlet_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT ck_menuitem_price CHECK (price >= 0)
);

-- Extension: M:N MenuItem - Ingredient (the recipe of each menu item)
CREATE TABLE MenuItemIngredient (
    item_id               INT           NOT NULL,
    ingredient_id         INT           NOT NULL,
    quantity_per_serving  DECIMAL(6,3)  NOT NULL,   -- in the ingredient's unit
    CONSTRAINT pk_menuitemingredient PRIMARY KEY (item_id, ingredient_id),
    CONSTRAINT fk_mii_item FOREIGN KEY (item_id)
        REFERENCES MenuItem (item_id) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_mii_ingredient FOREIGN KEY (ingredient_id)
        REFERENCES Ingredient (ingredient_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT ck_mii_quantity CHECK (quantity_per_serving > 0)
);

-- =====================================================================
-- 4. Where and when outlets operate
-- =====================================================================

CREATE TABLE Schedule (
    schedule_id   INT          NOT NULL AUTO_INCREMENT,
    outlet_id     INT          NOT NULL,
    location_id   INT          NOT NULL,
    service_date  DATE         NOT NULL,
    day_of_week   VARCHAR(9)   NOT NULL,          -- derived from service_date
    start_time    TIME         NOT NULL,
    end_time      TIME         NOT NULL,
    CONSTRAINT pk_schedule PRIMARY KEY (schedule_id),
    CONSTRAINT fk_schedule_outlet FOREIGN KEY (outlet_id)
        REFERENCES Outlet (outlet_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_schedule_location FOREIGN KEY (location_id)
        REFERENCES Location (location_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT ck_schedule_day CHECK (day_of_week IN
        ('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday')),
    CONSTRAINT ck_schedule_time CHECK (end_time > start_time)
);

-- Extension: campus events that drive demand at a location
CREATE TABLE CampusEvent (
    event_id             INT           NOT NULL AUTO_INCREMENT,
    location_id          INT           NOT NULL,
    name                 VARCHAR(100)  NOT NULL,
    event_type           VARCHAR(20)   NOT NULL,
    event_date           DATE          NOT NULL,
    start_time           TIME          NOT NULL,
    end_time             TIME          NOT NULL,
    expected_attendance  INT           NOT NULL,
    CONSTRAINT pk_campusevent PRIMARY KEY (event_id),
    CONSTRAINT fk_campusevent_location FOREIGN KEY (location_id)
        REFERENCES Location (location_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT ck_campusevent_type CHECK (event_type IN
        ('sports', 'career fair', 'concert', 'festival', 'orientation',
         'hackathon', 'lecture', 'club fair')),
    CONSTRAINT ck_campusevent_time CHECK (end_time > start_time),
    CONSTRAINT ck_campusevent_attendance CHECK (expected_attendance > 0)
);

-- Extension: promotions run by an outlet
CREATE TABLE Promotion (
    promotion_id  INT           NOT NULL AUTO_INCREMENT,
    outlet_id     INT           NOT NULL,
    code          VARCHAR(20)   NOT NULL,
    description   VARCHAR(255)  NOT NULL,
    discount_pct  TINYINT       NOT NULL,
    start_date    DATE          NOT NULL,
    end_date      DATE          NOT NULL,
    CONSTRAINT pk_promotion PRIMARY KEY (promotion_id),
    CONSTRAINT ak_promotion_code UNIQUE (code),
    CONSTRAINT fk_promotion_outlet FOREIGN KEY (outlet_id)
        REFERENCES Outlet (outlet_id) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT ck_promotion_discount CHECK (discount_pct BETWEEN 5 AND 50),
    CONSTRAINT ck_promotion_dates CHECK (end_date >= start_date)
);

-- =====================================================================
-- 5. Sales
-- =====================================================================

CREATE TABLE SalesOrder (
    order_id        INT           NOT NULL AUTO_INCREMENT,
    customer_id     INT           NOT NULL,
    schedule_id     INT           NOT NULL,
    promotion_id    INT           NULL,            -- extension: optional promotion
    order_datetime  DATETIME      NOT NULL,
    payment_method  VARCHAR(10)   NOT NULL,
    status          VARCHAR(10)   NOT NULL DEFAULT 'placed',
    total_amount    DECIMAL(8,2)  NOT NULL DEFAULT 0.00,   -- derived: lines minus discount
    CONSTRAINT pk_salesorder PRIMARY KEY (order_id),
    CONSTRAINT fk_salesorder_customer FOREIGN KEY (customer_id)
        REFERENCES Customer (customer_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_salesorder_schedule FOREIGN KEY (schedule_id)
        REFERENCES Schedule (schedule_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_salesorder_promotion FOREIGN KEY (promotion_id)
        REFERENCES Promotion (promotion_id) ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT ck_salesorder_payment CHECK (payment_method IN ('cash', 'card', 'mobile')),
    CONSTRAINT ck_salesorder_status CHECK (status IN ('placed', 'completed', 'cancelled')),
    CONSTRAINT ck_salesorder_total CHECK (total_amount >= 0)
);

-- Weak entity type / UML composition: PK = owner key + partial key
CREATE TABLE OrderItem (
    order_id    INT           NOT NULL,
    line_nr     INT           NOT NULL,
    item_id     INT           NOT NULL,
    quantity    INT           NOT NULL,
    unit_price  DECIMAL(6,2)  NOT NULL,           -- price at the time of the order
    line_total  DECIMAL(8,2)  GENERATED ALWAYS AS (quantity * unit_price) STORED,
    CONSTRAINT pk_orderitem PRIMARY KEY (order_id, line_nr),
    CONSTRAINT fk_orderitem_order FOREIGN KEY (order_id)
        REFERENCES SalesOrder (order_id) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_orderitem_item FOREIGN KEY (item_id)
        REFERENCES MenuItem (item_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT ck_orderitem_line CHECK (line_nr >= 1),
    CONSTRAINT ck_orderitem_qty CHECK (quantity > 0),
    CONSTRAINT ck_orderitem_price CHECK (unit_price >= 0)
);

-- Extension: 1:1 with SalesOrder (UNIQUE NOT NULL foreign key)
CREATE TABLE Payment (
    payment_id       INT           NOT NULL AUTO_INCREMENT,
    order_id         INT           NOT NULL,
    amount           DECIMAL(8,2)  NOT NULL,
    tip_amount       DECIMAL(6,2)  NOT NULL DEFAULT 0.00,
    card_brand       VARCHAR(12)   NULL,           -- NULL for cash payments
    transaction_ref  VARCHAR(20)   NOT NULL,
    paid_at          DATETIME      NOT NULL,
    payment_status   VARCHAR(10)   NOT NULL DEFAULT 'approved',
    CONSTRAINT pk_payment PRIMARY KEY (payment_id),
    CONSTRAINT ak_payment_order UNIQUE (order_id),
    CONSTRAINT ak_payment_ref UNIQUE (transaction_ref),
    CONSTRAINT fk_payment_order FOREIGN KEY (order_id)
        REFERENCES SalesOrder (order_id) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT ck_payment_amount CHECK (amount >= 0),
    CONSTRAINT ck_payment_tip CHECK (tip_amount >= 0),
    CONSTRAINT ck_payment_brand CHECK (card_brand IN ('visa', 'mastercard', 'amex', 'discover')),
    CONSTRAINT ck_payment_status CHECK (payment_status IN ('approved', 'refunded'))
);

-- =====================================================================
-- 6. Customer engagement
-- =====================================================================

CREATE TABLE Review (
    review_id    INT           NOT NULL AUTO_INCREMENT,
    customer_id  INT           NOT NULL,
    outlet_id    INT           NOT NULL,
    rating       TINYINT       NOT NULL,
    comment      VARCHAR(500)  NULL,
    review_date  DATE          NOT NULL,
    CONSTRAINT pk_review PRIMARY KEY (review_id),
    CONSTRAINT fk_review_customer FOREIGN KEY (customer_id)
        REFERENCES Customer (customer_id) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_review_outlet FOREIGN KEY (outlet_id)
        REFERENCES Outlet (outlet_id) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT ck_review_rating CHECK (rating BETWEEN 1 AND 5)
);

-- Extension: M:N Customer - Outlet
CREATE TABLE FavoriteOutlet (
    customer_id  INT   NOT NULL,
    outlet_id    INT   NOT NULL,
    added_date   DATE  NOT NULL,
    CONSTRAINT pk_favoriteoutlet PRIMARY KEY (customer_id, outlet_id),
    CONSTRAINT fk_favorite_customer FOREIGN KEY (customer_id)
        REFERENCES Customer (customer_id) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_favorite_outlet FOREIGN KEY (outlet_id)
        REFERENCES Outlet (outlet_id) ON DELETE CASCADE ON UPDATE CASCADE
);

-- Extension: unary M:N Customer - Customer.
-- Each friendship is stored once, with the smaller id first (CHECK).
-- MySQL does not allow a CHECK on a column whose foreign key has a
-- CASCADE action, so these two foreign keys use RESTRICT.
CREATE TABLE Friendship (
    customer_id_1  INT   NOT NULL,
    customer_id_2  INT   NOT NULL,
    since_date     DATE  NOT NULL,
    CONSTRAINT pk_friendship PRIMARY KEY (customer_id_1, customer_id_2),
    CONSTRAINT fk_friendship_customer1 FOREIGN KEY (customer_id_1)
        REFERENCES Customer (customer_id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_friendship_customer2 FOREIGN KEY (customer_id_2)
        REFERENCES Customer (customer_id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT ck_friendship_order CHECK (customer_id_1 < customer_id_2)
);

-- =====================================================================
-- 7. Supply side
-- =====================================================================

CREATE TABLE Purchase (
    purchase_id    INT            NOT NULL AUTO_INCREMENT,
    vendor_id      INT            NOT NULL,
    supplier_id    INT            NOT NULL,
    purchase_date  DATE           NOT NULL,
    category       VARCHAR(20)    NOT NULL,
    total_cost     DECIMAL(10,2)  NOT NULL DEFAULT 0.00,  -- derived: sum of PurchaseItem
    status         VARCHAR(10)    NOT NULL DEFAULT 'ordered',
    CONSTRAINT pk_purchase PRIMARY KEY (purchase_id),
    CONSTRAINT fk_purchase_vendor FOREIGN KEY (vendor_id)
        REFERENCES Vendor (vendor_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_purchase_supplier FOREIGN KEY (supplier_id)
        REFERENCES Supplier (supplier_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT ck_purchase_cost CHECK (total_cost >= 0),
    CONSTRAINT ck_purchase_status CHECK (status IN ('ordered', 'received', 'paid'))
);

-- Extension: weak entity type of Purchase (purchase lines)
CREATE TABLE PurchaseItem (
    purchase_id    INT            NOT NULL,
    line_nr        INT            NOT NULL,
    ingredient_id  INT            NOT NULL,
    quantity       DECIMAL(8,2)   NOT NULL,
    unit_cost      DECIMAL(7,2)   NOT NULL,
    line_cost      DECIMAL(10,2)  GENERATED ALWAYS AS (quantity * unit_cost) STORED,
    CONSTRAINT pk_purchaseitem PRIMARY KEY (purchase_id, line_nr),
    CONSTRAINT fk_purchaseitem_purchase FOREIGN KEY (purchase_id)
        REFERENCES Purchase (purchase_id) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_purchaseitem_ingredient FOREIGN KEY (ingredient_id)
        REFERENCES Ingredient (ingredient_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT ck_purchaseitem_line CHECK (line_nr >= 1),
    CONSTRAINT ck_purchaseitem_qty CHECK (quantity > 0),
    CONSTRAINT ck_purchaseitem_cost CHECK (unit_cost >= 0)
);

-- =====================================================================
-- 8. Indexes for frequent filters (InnoDB already indexes foreign keys)
-- =====================================================================
CREATE INDEX ix_schedule_date      ON Schedule (service_date);
CREATE INDEX ix_salesorder_date    ON SalesOrder (order_datetime);
CREATE INDEX ix_purchase_date      ON Purchase (purchase_date);
CREATE INDEX ix_campusevent_date   ON CampusEvent (event_date);
CREATE INDEX ix_ingredient_allergen ON Ingredient (allergen);
