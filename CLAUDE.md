# Husky Bites: project brief for Claude Code

## About this project

Husky Bites is a course project for *Data Management for Analytics* (Northeastern University). It models campus food trucks and fixed food stores in one database so that:

- **customers** can find the nearest, best-rated outlet that is open now, and
- **vendors** can see which locations, times and menu items bring sales, what their supplies cost, and whether they make a profit.

The project is implemented in **MySQL** first. **MongoDB** and **Neo4j** versions come later and must be built from the same data.

Completed milestones: proposal, conceptual model (EER + UML, Milestone 2), logical model (Milestone 3, 12 relations). The MySQL implementation extends the model to 22 tables; every extension is documented in `logical_model_addendum.md`.

## How to work with me

I am a student and I want to **learn**, not just receive finished files.

- **Explain before you change.** For every change, say what you will do and why, then do it.
- **Teach the concept** behind any new SQL feature (views, stored procedures, triggers, window functions, etc.) with a short example from this project.
- When I say "let me try", **do not write the solution**. Review my attempt, point out mistakes, and explain them.
- **Ask before** large changes: schema changes, regenerating data, renaming or deleting files.
- Keep explanations in plain language. I know ER modeling, normalization (1NF–4NF, BCNF) and ER-to-relational mapping well.
- When something breaks, help me add an entry to `challenges_log.md` (problem, cause, solution, lesson).

## Environment

- macOS (Apple Silicon), shell **zsh**.
- Python: use **`python3`**, never `python` (`python` is not installed on macOS).
- MySQL **8.0.16 or later** (needed for CHECK constraints). I run scripts in **MySQL Workbench**.
- The `mysql` command-line client may not be on PATH. On macOS it is usually at `/usr/local/mysql/bin/mysql`. Ask me before running anything against my MySQL server, and never run `DROP DATABASE` without asking.
- `generate_data.py` uses only the Python standard library (no pip installs).

## Folder structure

```
husky_bites/
├── CLAUDE.md                   this file
├── README.md                   run order for graders
├── schema.sql                  CREATE DATABASE + 22 CREATE TABLE statements
├── generate_data.py            random data generator (writes data.sql)
├── data.sql                    generated INSERT statements (~103,000 rows); never edit by hand
├── views.sql                   5 views
├── procedures.sql              6 stored procedures
├── procedures_demo.sql         tests every procedure, then restores the data
├── validation.sql              24 business-rule checks; every result must be 0
├── queries.sql                 26 analytical queries (Q0–Q25)
├── logical_model_addendum.md   documents the 10 new tables and model changes
├── challenges_log.md           problems met and how they were solved
├── milestone1_proposal.pdf     Milestone 1: project proposal (submitted)
├── milestone2_conceptual.pdf   Milestone 2: EER + UML conceptual model (submitted)
├── milestone3_logical.pdf      Milestone 3: logical (relational) model (submitted)
└── practice/                   my own learning attempts (separate husky_practice database)
```

(If the milestone files have different names in the folder, use the actual names.)

## Project milestones (read these for context)

The three submitted milestones are in this folder. They are the source of truth for the requirements and the original design. **They are submitted, so never edit them.** Any change to the design is documented in `logical_model_addendum.md` instead.

| Milestone | Contents | Use it for |
|---|---|---|
| **1. Project proposal** | The business problem: campus food trucks and a fixed store, scattered information for customers, and vendors who cannot see which locations, times and items sell or whether they make a profit | Why the project exists; every query should answer a question that traces back to this problem |
| **2. Conceptual model** (EER + UML) | 12 entity types (11 regular, 1 weak: OrderItem), 13 relationship types, all 1:N, with min/max cardinalities; UML class diagram with variables, types, methods and multiplicities; SalesOrder–OrderItem as a composition; derived attributes avg_rating, day_of_week, total_amount, line_total | The original entities, attributes, cardinalities and UML types |
| **3. Logical model** | 12 relations with PKs, FKs and NULL rules (all FKs NOT NULL); cardinalities not enforced (owns, makes, supplies, contains: minimum 1); normalization (4NF except documented derived attributes); domain constraints; referential actions (RESTRICT for history, CASCADE for order lines and reviews); soft deletion; UML-to-relational mapping | The design the MySQL schema must match for the 12 core tables |

How they relate to the implementation:

- **Milestone 3 + `logical_model_addendum.md` = the full design of the 22-table database.** The 12 core tables follow Milestone 3; the 10 extension tables and the changes (SalesOrder.promotion_id, derived Purchase.total_cost, Outlet.outlet_type as discriminator) are in the addendum.
- Known difference: Milestone 2's attribute list names OrderItem's key `order_item_id`, but its diagrams and Milestone 3 use the partial key `line_nr`. The implementation follows `line_nr`.
- Naming: the UML uses camelCase (`vendorId`); the EER, the logical model and MySQL use snake_case (`vendor_id`). They are the same attributes.
- The EER and UML diagrams must be redrawn to include the extension (see section 2 of the addendum). That is still on the to-do list.

## Run order

1. `schema.sql`: drops and recreates the `husky_bites` database (rebuilds from scratch)
2. `data.sql`: loads the data in one transaction (1–10 minutes in Workbench)
3. `views.sql`
4. `procedures.sql`
5. `validation.sql`: all 24 checks must return 0
6. `queries.sql` (Q16 uses the view v_order_details)
7. `procedures_demo.sql` (optional)

Load `schema.sql` and `data.sql` from Terminal with `/opt/homebrew/bin/mysql -u root < schema.sql` (root has no password locally). Workbench's *Run SQL Script* tool fails on macOS; run the other files in Workbench with ⚡.

Rule: **everything is done through scripts.** The database must always be rebuildable from scratch by running the scripts in order. Never fix data by hand.

## The data model (22 tables)

Create in this dependency order (drop in reverse):

| Layer | Tables |
|---|---|
| 1 | Vendor, Cuisine, Location, Customer, Supplier, Ingredient |
| 2 | Outlet, CampusEvent, Friendship, Purchase |
| 3 | FoodTruck, FixedStore, MenuItem, Schedule, Promotion, Review, FavoriteOutlet, PurchaseItem |
| 4 | MenuItemIngredient, SalesOrder |
| 5 | OrderItem, Payment |

Milestone 3 tables (12): Vendor, Cuisine, Outlet, Location, Schedule, MenuItem, Customer, SalesOrder, OrderItem, Review, Supplier, Purchase.
Extension tables (10): FoodTruck, FixedStore, Payment, Ingredient, MenuItemIngredient, PurchaseItem, Friendship, FavoriteOutlet, CampusEvent, Promotion.

### Design decisions (keep these consistent)

- **Weak entities:** OrderItem PK = {order_id, line_nr}; PurchaseItem PK = {purchase_id, line_nr}. ON DELETE CASCADE from the owner (UML composition).
- **Specialization:** Outlet ⇒ FoodTruck, FixedStore (total, disjoint). Superclass + subclass relations; subclass PK = outlet_id is also the FK. `outlet_type` is the discriminator.
- **1:1:** Payment.order_id is UNIQUE NOT NULL (an order has 0..1 payment).
- **Unary M:N:** Friendship(customer_id_1, customer_id_2) stored once with CHECK (customer_id_1 < customer_id_2). Its FKs use RESTRICT because MySQL rejects a CHECK on columns whose FK has a CASCADE action (error 3823).
- **Optional FK:** SalesOrder.promotion_id is the only NULL ALLOWED foreign key, with ON DELETE SET NULL. All other FKs are NOT NULL.
- **Referential actions:** RESTRICT for history (orders, purchases, schedules, menu items); CASCADE for dependent data (order lines, purchase lines, payments, reviews, favorites, subclasses, recipes, promotions). ON UPDATE CASCADE except Friendship.
- **Soft deletion:** retire data with Vendor.status, Outlet.active_status and MenuItem.is_available instead of deleting rows that have history.
- **Derived attributes:** `line_total` (OrderItem) and `line_cost` (PurchaseItem) are STORED generated columns, so never include them in an INSERT. `total_amount` (lines minus promotion discount), `total_cost` (sum of purchase lines), `avg_rating` and `day_of_week` are maintained by the application and checked by `validation.sql`.
- `OrderItem.unit_price` is the price at order time, deliberately separate from `MenuItem.price` (about 6% of older lines were sold before a price increase).

### Conventions

- Tables in PascalCase, columns in snake_case.
- Constraint name prefixes: `pk_`, `ak_` (UNIQUE / alternative key), `fk_`, `ck_`, `ix_` (index).
- Money is always `DECIMAL`, never FLOAT/DOUBLE.
- Views are named `v_...`, stored procedures `sp_...`, functions `fn_...`, triggers `trg_...`.
- Every query in `queries.sql` starts with a comment stating the business question it answers.
- **Any schema change must also be reflected in `logical_model_addendum.md`**, so the logical model and the database never disagree.

## The data generator

- `generate_data.py`, seed **6700**, data period **2026-09-01 to 2026-12-10** (extended from Nov 13 on 2026-12-06, so the data covers the presentation day).
- Main volumes: 2,500 customers, 60 outlets (55 food trucks, 5 fixed stores), 40 vendors, 27,300 orders, ~52,600 order lines, 6,100 reviews, ~6,800 friendships (134,606 rows in total).
- Built-in patterns: customers' cuisine tastes follow their department; ~70% of friendships are within a department; campus events raise demand and trucks follow events; promotions raise demand; supply cost is 45–110% of each vendor's sales, enforced exactly (37 vendors profit, 3 lose up to 5%); food cost is ~26% of menu price on average; review text mentions the dish that was ordered.
- Calendar: Thanksgiving break Nov 25–29 (few trucks, fixed stores on short hours and closed Nov 26, demand halved); football Saturdays end Nov 21; December events: Winter Concert (Dec 3), Winter Lights Festival (Dec 5), Capstone Project Expo (Dec 8).
- All money calculations use Python `Decimal` with ROUND_HALF_UP, matching MySQL's exact DECIMAL rounding.
- **Changing anything in the generator changes the random sequence and therefore all downstream data.** After any change: regenerate, reload, rerun `validation.sql`, and recheck the hard-coded examples in `queries.sql`:
  - Q1 and Q17 use `@when = '2026-11-12 12:30:00'`
  - Q17 uses `@avoid = 'peanut'`
  - Q21 uses `@customer = 195` (Jack Joshi, an Arts and Design student with 9 friends); it must still return results

## Current status

Done:
- [x] schema.sql (22 tables), data.sql, validation.sql (24 checks), queries.sql (26 queries)
- [x] logical_model_addendum.md
- [x] Files renamed without number prefixes
- [x] `README.md` with the run order
- [x] `challenges_log.md` (11 entries so far)

To do, roughly in this order:
- [x] Loaded in MySQL (Homebrew server): 134,606 rows (data to 2026-12-10), all 24 validation checks return 0
- [x] `views.sql`: v_outlet_summary, v_order_details, v_vendor_performance, v_menu_item_profile, v_customer_activity
- [x] `procedures.sql`: sp_refresh_outlet_rating, sp_place_order (JSON items, transaction), sp_complete_order, sp_cancel_order, sp_open_outlets_near, sp_vendor_report; tested by `procedures_demo.sql`
- [ ] Practice: rebuild the core tables myself in the `practice/` folder, using a separate `husky_practice` database (never in `husky_bites`)
- [ ] Run views.sql, procedures.sql and procedures_demo.sql in Workbench and confirm they work on my server
- [ ] Write about 8 queries myself, building from simple SELECT to window functions
- [ ] Keep adding to `challenges_log.md` whenever something breaks
- [ ] Update the EER and UML diagrams using section 2 of the addendum
- [ ] Later: export from MySQL to MongoDB (orders with embedded items and payment) and Neo4j (customers, outlets, friendships, favorites); MySQL stays the single source of truth

## Do not

- Do not edit `data.sql` by hand; change `generate_data.py` and regenerate.
- Do not insert values into generated columns (`line_total`, `line_cost`).
- Do not use FLOAT or DOUBLE for money.
- Do not change the schema without updating `logical_model_addendum.md`.
- Do not write solutions for exercises I said I want to try myself.
