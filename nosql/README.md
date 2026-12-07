# Husky Bites: NoSQL sample (MongoDB and Neo4j)

MySQL stays the single source of truth. `export_nosql.py` reads `data.sql`, picks a small,
consistent sample (every reference points to a record in the sample), and writes the load files.

```
python3 nosql/export_nosql.py        # run from the husky_bites folder; regenerates everything below
```

| File | Use |
|---|---|
| `mongodb/load_data.js` | `mongosh nosql/mongodb/load_data.js`, or paste into the Atlas / Compass shell |
| `mongodb/json/*.json` | Same documents as Extended JSON, for Atlas / Compass "Import JSON" (one file per collection) |
| `neo4j/load_data.cypher` | Paste into Neo4j Browser / Aura (enable multi-statement queries) |

## The sample

Customer 195 (the Q21 example) and their 7 friends; the 5 fixed stores and food trucks 7 and 29;
10 of these customers' orders at these outlets (1 cancelled, 1 with a promotion); 10 of their reviews;
and the vendors, cuisines and menu items these records refer to.

## MongoDB design (5 collections)

| Collection | Docs | Design choice |
|---|---|---|
| `vendors` | 6 | One document per vendor |
| `outlets` | 7 | Menu items **embedded** (always read with the outlet); cuisine embedded; specialization as an optional `truck` or `store` sub-document |
| `customers` | 8 | Friendship (unary M:N) and favorites as **arrays of ids** |
| `orders` | 10 | Order lines (weak entity) and payment (1:1) **embedded**; item name copied as a snapshot at order time |
| `reviews` | 10 | **Referenced** by `customer_id` / `outlet_id`: reviews grow without limit, so they are not embedded |

Money uses `NumberDecimal` (Decimal128), matching the "never FLOAT for money" rule. `avg_rating` is
not stored; queries derive it from `reviews`.

## Neo4j design

Nodes: `Vendor`, `Cuisine`, `Outlet` (with a second label `FoodTruck` or `FixedStore`), `Customer`, `MenuItem`.
Relationships: `OWNS`, `SERVES_CUISINE`, `SELLS`, `FRIENDS_WITH`, `FAVORITE`, `REVIEWED {rating, comment}`,
`ORDERED_FROM {order_id, status, total_amount}`, `BOUGHT {order_id, quantity, unit_price}`.

Neo4j has no exact decimal type, so money is stored as a float in the graph. This is acceptable for
the graph queries here (relationships, not accounting); MySQL and MongoDB keep exact amounts.
