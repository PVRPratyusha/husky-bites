# Husky Bites: Logical Model Addendum (Model Extension)

The Milestone 3 logical model defined 12 relations. For the implementation, the model was extended with 10 relations so that the database can answer questions about food safety, food cost, demand drivers and social recommendations, and so that the same data supports the later MongoDB and Neo4j work. This addendum documents every change so that the EER/UML diagrams, the logical model and the MySQL schema stay consistent.

## 1. Changes to the Milestone 3 relations

| Relation | Change | Reason |
|---|---|---|
| SalesOrder | New foreign key *promotion_id*, NULL ALLOWED, ON DELETE SET NULL | An order may use at most one promotion, and most orders use none |
| SalesOrder | total_amount is now the sum of line_total minus the promotion discount | Discounts are part of the amount the customer pays |
| Purchase | total_cost is now derived as the sum of line_cost in PurchaseItem | Purchases are recorded line by line |
| Purchase | category takes the ingredient categories (produce, meat and seafood, dairy and eggs, bakery, dry goods, spices and sauces, beverages) | Each purchase line must match the purchase category |
| Outlet | outlet_type is now the discriminator of a specialization | FoodTruck and FixedStore have their own attributes |

## 2. New entity types and relationship types (for the EER and UML diagrams)

| Relationship type | Entity types | EER cardinalities | UML multiplicity |
|---|---|---|---|
| specialization of Outlet | Outlet ⇒ FoodTruck, FixedStore | total, disjoint (discriminator outlet_type) | generalization {complete, disjoint} |
| hasPayment | SalesOrder – Payment | an order has 0..1 payment; a payment belongs to 1..1 order | SalesOrder 1 – 0..1 Payment |
| madeOf (attribute quantity_per_serving) | MenuItem – Ingredient | an item has 1..N ingredients; an ingredient is used in 0..N items | MenuItem * – 1..* Ingredient |
| includes (identifying) | Purchase – PurchaseItem (weak, partial key line_nr) | a purchase has 1..N lines; a line belongs to 1..1 purchase | composition, Purchase 1 – 1..* PurchaseItem |
| bought | Ingredient – PurchaseItem | an ingredient appears in 0..N lines; a line buys 1..1 ingredient | Ingredient 1 – * PurchaseItem |
| friendOf (unary, attribute since_date) | Customer – Customer | 0..N to 0..N | Customer * – * Customer |
| favorites (attribute added_date) | Customer – Outlet | 0..N to 0..N | Customer * – * Outlet |
| hostsEvent | Location – CampusEvent | a location hosts 0..N events; an event is at 1..1 location | Location 1 – * CampusEvent |
| runs | Outlet – Promotion | an outlet runs 0..N promotions; a promotion belongs to 1..1 outlet | Outlet 1 – * Promotion |
| appliedTo | Promotion – SalesOrder | a promotion is used by 0..N orders; an order uses 0..1 promotion | Promotion 0..1 – * SalesOrder |

## 3. New relations

**Bold** = primary key, *italics* = foreign key.

**FoodTruck**(***outlet_id***, plate_no, truck_length_ft, max_orders_per_hour)

**FixedStore**(***outlet_id***, building_name, unit_no, seating_capacity, square_feet)

**Ingredient**(**ingredient_id**, name, category, unit, cost_per_unit, allergen)

**MenuItemIngredient**(***item_id*, *ingredient_id***, quantity_per_serving)

**PurchaseItem**(***purchase_id*, line_nr**, *ingredient_id*, quantity, unit_cost, line_cost)

**Payment**(**payment_id**, *order_id*, amount, tip_amount, card_brand, transaction_ref, paid_at, payment_status)

**Friendship**(***customer_id_1*, *customer_id_2***, since_date)

**FavoriteOutlet**(***customer_id*, *outlet_id***, added_date)

**CampusEvent**(**event_id**, *location_id*, name, event_type, event_date, start_time, end_time, expected_attendance)

**Promotion**(**promotion_id**, *outlet_id*, code, description, discount_pct, start_date, end_date)

Alternative keys (UNIQUE): FoodTruck.plate_no, Ingredient.name, Payment.order_id, Payment.transaction_ref, Promotion.code.

## 4. Foreign keys, NULL rules and referential actions

| Relation | Foreign key | References | NULL rule | ON DELETE | ON UPDATE |
|---|---|---|---|---|---|
| FoodTruck | outlet_id (also PK) | Outlet | NOT NULL | CASCADE | CASCADE |
| FixedStore | outlet_id (also PK) | Outlet | NOT NULL | CASCADE | CASCADE |
| MenuItemIngredient | item_id (part of PK) | MenuItem | NOT NULL | CASCADE | CASCADE |
| MenuItemIngredient | ingredient_id (part of PK) | Ingredient | NOT NULL | RESTRICT | CASCADE |
| PurchaseItem | purchase_id (part of PK) | Purchase | NOT NULL | CASCADE | CASCADE |
| PurchaseItem | ingredient_id | Ingredient | NOT NULL | RESTRICT | CASCADE |
| Payment | order_id (UNIQUE) | SalesOrder | NOT NULL | CASCADE | CASCADE |
| Friendship | customer_id_1 (part of PK) | Customer | NOT NULL | RESTRICT | RESTRICT |
| Friendship | customer_id_2 (part of PK) | Customer | NOT NULL | RESTRICT | RESTRICT |
| FavoriteOutlet | customer_id (part of PK) | Customer | NOT NULL | CASCADE | CASCADE |
| FavoriteOutlet | outlet_id (part of PK) | Outlet | NOT NULL | CASCADE | CASCADE |
| CampusEvent | location_id | Location | NOT NULL | RESTRICT | CASCADE |
| Promotion | outlet_id | Outlet | NOT NULL | CASCADE | CASCADE |
| SalesOrder | promotion_id | Promotion | **NULL ALLOWED** | **SET NULL** | CASCADE |

SalesOrder.promotion_id is the only foreign key in the model that allows NULL, because the minimum cardinality of appliedTo on the order side is 0. It is also the only one that uses SET NULL: if a promotion is deleted, its orders are kept and simply lose the reference.

Friendship uses RESTRICT because its two foreign key columns are also used in the CHECK constraint customer_id_1 < customer_id_2, and MySQL does not allow a CHECK constraint on columns whose foreign key has a CASCADE action.

## 5. Mapping decisions

**a. Specialization (Outlet ⇒ FoodTruck, FixedStore).** The specialization is mapped with one relation for the superclass and one for each subclass. Each subclass relation uses the superclass key outlet_id as both its primary key and its foreign key. outlet_type is kept in Outlet as the discriminator, so queries can tell the subclass without a join.

**b. 1:1 relationship (SalesOrder – Payment).** The foreign key is placed in Payment, the existence-dependent side, and declared UNIQUE and NOT NULL. UNIQUE enforces the maximum of one payment per order, and NOT NULL enforces that every payment belongs to an order.

**c. Unary M:N relationship (Friendship).** Mapped as a new relation with two foreign keys to Customer, with role names customer_id_1 and customer_id_2. Each friendship is stored once, with the smaller customer id first (CHECK constraint), so no friendship is duplicated and no customer is their own friend.

**d. Weak entity type (PurchaseItem).** The primary key is the owner's key plus the partial key: {purchase_id, line_nr}. This mirrors OrderItem.

**e. M:N relationships with attributes (MenuItemIngredient, FavoriteOutlet).** Mapped as new relations whose primary key combines both foreign keys. The relationship attributes (quantity_per_serving, added_date) go in the new relation.

**f. Derived attributes.** line_cost (PurchaseItem) and line_total (OrderItem) are MySQL generated columns, so they can never be inconsistent with their inputs. total_amount, total_cost and avg_rating are maintained by the application, and their consistency is verified by the validation script.

## 6. Cardinalities not enforced by the relational model

These are verified by `validation.sql` (all checks return 0):

| Rule | Why it is not enforced | Validation check |
|---|---|---|
| Every outlet is a food truck or a fixed store (total specialization) | Nothing forces an Outlet row to appear in a subclass relation | V06, V08 |
| No outlet is both a food truck and a fixed store (disjoint) | The two subclass relations are independent | V07 |
| A purchase has at least one purchase line (1..N) | Minimum of 1 on the "one" side of a 1:N | V05 |
| A menu item has at least one ingredient (1..N) | Minimum of 1 on an M:N | V24 |
| A promotion only applies to orders of its outlet, during its dates | A cross-table rule | V12 |
| A payment's amount equals its order's total | A cross-table rule | V13 |

## 7. Normalization

All new relations are in 4NF. FoodTruck, FixedStore, Ingredient, Payment, CampusEvent and Promotion have a single-attribute primary key, and every non-key attribute describes that key directly; plate_no, transaction_ref and code are unique and therefore alternative keys, not transitive dependencies. In the relations with composite keys (MenuItemIngredient, PurchaseItem, Friendship, FavoriteOutlet), every non-key attribute depends on the whole key. In PurchaseItem, line_cost depends on {quantity, unit_cost}, which is the same documented derived-attribute exception as line_total in OrderItem.

## 8. Implementation files (run in this order)

1. `schema.sql`: creates the database and all 22 tables.
2. `data.sql`: loads about 103,000 rows (generated by `generate_data.py`, seed 6700).
3. `views.sql`: 5 views.
4. `procedures.sql`: 6 stored procedures; `procedures_demo.sql` tests them.
5. `validation.sql`: checks 24 business rules; every check should return 0.
6. `queries.sql`: 26 analytical queries.
