"""
Husky Bites - export a small, consistent sample of data.sql to MongoDB and Neo4j.

Run from the husky_bites folder:   python3 nosql/export_nosql.py

MySQL (data.sql) stays the single source of truth: this script only reads it,
picks a subset in which every reference points to a record that is also in the
subset, and writes:

  nosql/mongodb/load_data.js       mongosh script (drops and reloads 5 collections)
  nosql/mongodb/json/*.json        the same documents as Extended JSON (Atlas / Compass import)
  nosql/neo4j/load_data.cypher     Cypher script (deletes and reloads the graph)

How the subset is chosen (deterministic, no randomness):
  customers  customer 195 (the Q21 example) and all 7 of their friends
  outlets    the 5 fixed stores (all were used by these customers) and the 2 food
             trucks that have both orders and reviews from these customers (7, 29)
  orders     10 orders by these customers at these outlets: one per outlet first,
             then the next ones by order_id
  reviews    reviews by these customers at these outlets (first 10 by review_id)
  vendors, cuisines, menu items, locations: whatever the records above refer to
"""

import json
import re
import sys
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_SQL = ROOT / "data.sql"
OUT_MONGO = ROOT / "nosql" / "mongodb"
OUT_NEO4J = ROOT / "nosql" / "neo4j"

ANCHOR_CUSTOMER = 195
TRUCKS = [7, 29]
N_ORDERS = 10
N_REVIEWS = 10

# ---------------------------------------------------------------------------
# 1. Read data.sql into {table: [row dict, ...]}
# ---------------------------------------------------------------------------
TOKEN = re.compile(r"'[^']*'|NULL|TRUE|FALSE|-?\d+(?:\.\d+)?")


def convert(tok):
    if tok == "NULL":
        return None
    if tok in ("TRUE", "FALSE"):
        return tok == "TRUE"
    if tok.startswith("'"):
        return tok[1:-1]
    return Decimal(tok) if "." in tok else int(tok)


def read_tables(path):
    sql = path.read_text(encoding="utf-8")
    if "\\'" in sql or "''" in sql:
        sys.exit("data.sql contains escaped quotes; the simple parser cannot read it.")
    tables = defaultdict(list)
    for m in re.finditer(r"INSERT INTO (\w+) \(([^)]*)\) VALUES\n(.*?);\n", sql, re.S):
        table = m.group(1)
        cols = [c.strip() for c in m.group(2).split(",")]
        for line in m.group(3).splitlines():
            line = line.strip().rstrip(",")
            if line:
                vals = [convert(t) for t in TOKEN.findall(line[1:-1])]
                if len(vals) != len(cols):
                    sys.exit(f"Could not parse a {table} row: {line}")
                tables[table].append(dict(zip(cols, vals)))
    return tables


T = read_tables(DATA_SQL)


def by_id(table, key):
    return {r[key]: r for r in T[table]}


vendor = by_id("Vendor", "vendor_id")
cuisine = by_id("Cuisine", "cuisine_id")
location = by_id("Location", "location_id")
outlet = by_id("Outlet", "outlet_id")
truck = by_id("FoodTruck", "outlet_id")
store = by_id("FixedStore", "outlet_id")
customer = by_id("Customer", "customer_id")
schedule = by_id("Schedule", "schedule_id")
promotion = by_id("Promotion", "promotion_id")
ingredient = by_id("Ingredient", "ingredient_id")
menu_item = by_id("MenuItem", "item_id")
payment = {r["order_id"]: r for r in T["Payment"]}

order_lines = defaultdict(list)
for r in T["OrderItem"]:
    order_lines[r["order_id"]].append(r)

item_allergens = defaultdict(set)
for r in T["MenuItemIngredient"]:
    a = ingredient[r["ingredient_id"]]["allergen"]
    if a:
        item_allergens[r["item_id"]].add(a)

# ---------------------------------------------------------------------------
# 2. Choose the subset
# ---------------------------------------------------------------------------
friendships = [f for f in T["Friendship"]
               if ANCHOR_CUSTOMER in (f["customer_id_1"], f["customer_id_2"])]
cust_ids = sorted({ANCHOR_CUSTOMER}
                  | {f["customer_id_1"] for f in friendships}
                  | {f["customer_id_2"] for f in friendships})

fixed_ids = sorted(o["outlet_id"] for o in T["Outlet"] if o["outlet_type"] == "fixed store")
outlet_ids = fixed_ids + TRUCKS

candidates = [o for o in T["SalesOrder"]
              if o["customer_id"] in cust_ids
              and schedule[o["schedule_id"]]["outlet_id"] in outlet_ids]
chosen, seen_outlets = [], set()
for o in candidates:                                  # one order per outlet first
    oid = schedule[o["schedule_id"]]["outlet_id"]
    if oid not in seen_outlets:
        chosen.append(o)
        seen_outlets.add(oid)
for o in candidates:                                  # then fill up by order_id
    if len(chosen) >= N_ORDERS:
        break
    if o not in chosen:
        chosen.append(o)
orders = sorted(chosen[:N_ORDERS], key=lambda o: o["order_id"])

reviews = [r for r in T["Review"]
           if r["customer_id"] in cust_ids and r["outlet_id"] in outlet_ids][:N_REVIEWS]
favorites = [f for f in T["FavoriteOutlet"]
             if f["customer_id"] in cust_ids and f["outlet_id"] in outlet_ids]

vendor_ids = sorted({outlet[o]["vendor_id"] for o in outlet_ids})
cuisine_ids = sorted({outlet[o]["cuisine_id"] for o in outlet_ids})

# ---------------------------------------------------------------------------
# 3. Build the MongoDB documents
# ---------------------------------------------------------------------------
CENT = Decimal("0.01")


def money(x):
    return Decimal(x).quantize(CENT, rounding=ROUND_HALF_UP)


def friends_of(cid):
    out = []
    for f in T["Friendship"]:
        if f["customer_id_1"] == cid and f["customer_id_2"] in cust_ids:
            out.append(f["customer_id_2"])
        elif f["customer_id_2"] == cid and f["customer_id_1"] in cust_ids:
            out.append(f["customer_id_1"])
    return sorted(out)


def dt(s):                       # 'YYYY-MM-DD[ HH:MM:SS]' -> marker for a BSON date
    return {"$date": s.replace(" ", "T") + ("Z" if " " in s else "T00:00:00Z")}


vendors_docs = [{
    "_id": v["vendor_id"],
    "business_name": v["business_name"],
    "owner_name": v["owner_name"],
    "phone": v["phone"],
    "email": v["email"],
    "license_no": v["license_no"],
    "join_date": dt(v["join_date"]),
    "status": v["status"],
} for v in (vendor[i] for i in vendor_ids)]

outlets_docs = []
for oid in outlet_ids:
    o = outlet[oid]
    c = cuisine[o["cuisine_id"]]
    doc = {
        "_id": oid,
        "vendor_id": o["vendor_id"],
        "name": o["name"],
        "outlet_type": o["outlet_type"],
        "cuisine": {"name": c["name"], "description": c["description"]},
        "active_status": o["active_status"],
    }
    if oid in truck:                       # specialization: only the fields that apply
        t = truck[oid]
        doc["truck"] = {"plate_no": t["plate_no"], "truck_length_ft": t["truck_length_ft"],
                        "max_orders_per_hour": t["max_orders_per_hour"]}
    else:
        s = store[oid]
        doc["store"] = {"building_name": s["building_name"], "unit_no": s["unit_no"],
                        "seating_capacity": s["seating_capacity"], "square_feet": s["square_feet"]}
    doc["menu"] = [{
        "item_id": m["item_id"],
        "item_name": m["item_name"],
        "category": m["category"],
        "price": m["price"],
        "is_vegetarian": m["is_vegetarian"],
        "is_available": m["is_available"],
        "allergens": sorted(item_allergens[m["item_id"]]),
    } for m in T["MenuItem"] if m["outlet_id"] == oid]
    outlets_docs.append(doc)

customers_docs = [{
    "_id": c["customer_id"],
    "name": c["name"],
    "customer_type": c["customer_type"],
    "email": c["email"],
    "department": c["department"],
    "registration_date": dt(c["registration_date"]),
    "friend_ids": friends_of(c["customer_id"]),
    "favorite_outlet_ids": sorted(f["outlet_id"] for f in favorites
                                  if f["customer_id"] == c["customer_id"]),
} for c in (customer[i] for i in cust_ids)]

orders_docs = []
for o in orders:
    s = schedule[o["schedule_id"]]
    loc = location[s["location_id"]]
    lines = [{
        "line_nr": li["line_nr"],
        "item_id": li["item_id"],
        "item_name": menu_item[li["item_id"]]["item_name"],   # snapshot at order time
        "quantity": li["quantity"],
        "unit_price": li["unit_price"],
        "line_total": money(li["quantity"] * li["unit_price"]),
    } for li in sorted(order_lines[o["order_id"]], key=lambda x: x["line_nr"])]
    doc = {
        "_id": o["order_id"],
        "customer_id": o["customer_id"],
        "outlet_id": s["outlet_id"],
        "order_datetime": dt(o["order_datetime"]),
        "served_at": {
            "location": loc["name"],
            "campus_area": loc["campus_area"],
            "service_date": dt(s["service_date"]),
            "day_of_week": s["day_of_week"],
        },
        "payment_method": o["payment_method"],
        "status": o["status"],
        "items": lines,
        "total_amount": o["total_amount"],
    }
    if o["promotion_id"] is not None:
        p = promotion[o["promotion_id"]]
        doc["promotion"] = {"code": p["code"], "discount_pct": p["discount_pct"]}
    p = payment.get(o["order_id"])
    if p:
        doc["payment"] = {
            "amount": p["amount"], "tip_amount": p["tip_amount"],
            "card_brand": p["card_brand"], "transaction_ref": p["transaction_ref"],
            "paid_at": dt(p["paid_at"]), "payment_status": p["payment_status"],
        }
    orders_docs.append(doc)

reviews_docs = [{
    "_id": r["review_id"],
    "customer_id": r["customer_id"],
    "outlet_id": r["outlet_id"],
    "rating": r["rating"],
    "comment": r["comment"],
    "review_date": dt(r["review_date"]),
} for r in reviews]

collections = {
    "vendors": vendors_docs,
    "outlets": outlets_docs,
    "customers": customers_docs,
    "orders": orders_docs,
    "reviews": reviews_docs,
}

# Consistency checks: every reference must point inside the sample.
ids = {name: {d["_id"] for d in docs} for name, docs in collections.items()}
for d in outlets_docs:
    assert d["vendor_id"] in ids["vendors"]
for d in customers_docs:
    assert set(d["friend_ids"]) <= ids["customers"]
    assert set(d["favorite_outlet_ids"]) <= ids["outlets"]
for d in orders_docs + reviews_docs:
    assert d["customer_id"] in ids["customers"] and d["outlet_id"] in ids["outlets"]
for d in orders_docs:                     # derived total = lines minus promotion discount
    gross = sum(li["line_total"] for li in d["items"])
    pct = d.get("promotion", {}).get("discount_pct", 0)
    assert money(gross * (100 - pct) / 100) == d["total_amount"], d["_id"]

# ---------------------------------------------------------------------------
# 4. Write the MongoDB files
# ---------------------------------------------------------------------------


def to_ejson(x):
    """Python value -> Extended JSON value (money stays exact as Decimal128)."""
    if isinstance(x, Decimal):
        return {"$numberDecimal": str(x)}
    if isinstance(x, dict):
        return {k: to_ejson(v) for k, v in x.items()}
    if isinstance(x, list):
        return [to_ejson(v) for v in x]
    return x


def to_js(x, indent=2, level=0):
    """Python value -> mongosh literal (NumberDecimal / ISODate)."""
    pad, pad_in = " " * (indent * level), " " * (indent * (level + 1))
    if isinstance(x, Decimal):
        return f'NumberDecimal("{x}")'
    if isinstance(x, dict) and set(x) == {"$date"}:
        return f'ISODate("{x["$date"]}")'
    if isinstance(x, dict):
        body = ",\n".join(f"{pad_in}{k}: {to_js(v, indent, level + 1)}" for k, v in x.items())
        return "{\n" + body + "\n" + pad + "}"
    if isinstance(x, list):
        if not x:
            return "[]"
        if all(not isinstance(v, (dict, list)) for v in x):
            return "[" + ", ".join(to_js(v) for v in x) + "]"
        body = ",\n".join(pad_in + to_js(v, indent, level + 1) for v in x)
        return "[\n" + body + "\n" + pad + "]"
    return json.dumps(x)


(OUT_MONGO / "json").mkdir(parents=True, exist_ok=True)
for name, docs in collections.items():
    with open(OUT_MONGO / "json" / f"{name}.json", "w", encoding="utf-8") as f:
        json.dump(to_ejson(docs), f, indent=2)
        f.write("\n")

with open(OUT_MONGO / "load_data.js", "w", encoding="utf-8") as f:
    f.write("// Husky Bites - MongoDB sample data (generated by nosql/export_nosql.py; do not edit)\n")
    f.write("// Run:  mongosh nosql/mongodb/load_data.js   (or paste into the Atlas / Compass shell)\n\n")
    f.write('db = db.getSiblingDB("husky_bites");\n\n')
    for name, docs in collections.items():
        f.write(f"db.{name}.drop();\n")
        f.write(f"db.{name}.insertMany({to_js(docs)});\n\n")
    f.write("// Counts after loading\n")
    for name in collections:
        f.write(f'print("{name}: " + db.{name}.countDocuments());\n')

# ---------------------------------------------------------------------------
# 5. Write the Neo4j file
# ---------------------------------------------------------------------------


def cy(x):
    """Python value -> Cypher literal. Neo4j has no decimal type, so money is a float."""
    if x is None:
        return "null"
    if isinstance(x, bool):
        return "true" if x else "false"
    if isinstance(x, Decimal):
        return str(x)
    if isinstance(x, int):
        return str(x)
    if isinstance(x, list):
        return "[" + ", ".join(cy(v) for v in x) + "]"
    return json.dumps(x)


def props(d):
    return "{" + ", ".join(f"{k}: {cy(v)}" for k, v in d.items()) + "}"


def date(s):
    return f'date("{s}")'


lines = [
    "// Husky Bites - Neo4j sample graph (generated by nosql/export_nosql.py; do not edit)",
    "// Same sample as the MongoDB files. Run the whole script in Neo4j Browser / Aura.",
    "",
    "MATCH (n) DETACH DELETE n;",
    "",
    "CREATE CONSTRAINT customer_id IF NOT EXISTS FOR (c:Customer) REQUIRE c.customer_id IS UNIQUE;",
    "CREATE CONSTRAINT outlet_id IF NOT EXISTS FOR (o:Outlet) REQUIRE o.outlet_id IS UNIQUE;",
    "CREATE CONSTRAINT vendor_id IF NOT EXISTS FOR (v:Vendor) REQUIRE v.vendor_id IS UNIQUE;",
    "CREATE CONSTRAINT cuisine_name IF NOT EXISTS FOR (c:Cuisine) REQUIRE c.name IS UNIQUE;",
    "CREATE CONSTRAINT item_id IF NOT EXISTS FOR (m:MenuItem) REQUIRE m.item_id IS UNIQUE;",
    "",
    "// Nodes",
]
for v in (vendor[i] for i in vendor_ids):
    lines.append(f"CREATE (:Vendor {props({'vendor_id': v['vendor_id'], 'business_name': v['business_name'], 'owner_name': v['owner_name'], 'status': v['status']})});")
for c in (cuisine[i] for i in cuisine_ids):
    lines.append(f"CREATE (:Cuisine {props({'name': c['name'], 'description': c['description']})});")
for oid in outlet_ids:
    o = outlet[oid]
    label = ":Outlet:FoodTruck" if o["outlet_type"] == "food truck" else ":Outlet:FixedStore"
    lines.append(f"CREATE ({label} {props({'outlet_id': oid, 'name': o['name'], 'outlet_type': o['outlet_type'], 'active_status': o['active_status']})});")
for c in (customer[i] for i in cust_ids):
    lines.append(f"CREATE (:Customer {props({'customer_id': c['customer_id'], 'name': c['name'], 'customer_type': c['customer_type'], 'department': c['department']})});")
for m in T["MenuItem"]:
    if m["outlet_id"] in outlet_ids:
        lines.append(f"CREATE (:MenuItem {props({'item_id': m['item_id'], 'item_name': m['item_name'], 'category': m['category'], 'price': m['price'], 'is_vegetarian': m['is_vegetarian'], 'is_available': m['is_available'], 'allergens': sorted(item_allergens[m['item_id']])})});")

lines += ["", "// Relationships"]
for oid in outlet_ids:
    o = outlet[oid]
    lines.append(f"MATCH (v:Vendor {{vendor_id: {o['vendor_id']}}}), (o:Outlet {{outlet_id: {oid}}}) CREATE (v)-[:OWNS]->(o);")
    lines.append(f"MATCH (o:Outlet {{outlet_id: {oid}}}), (c:Cuisine {{name: {cy(cuisine[o['cuisine_id']]['name'])}}}) CREATE (o)-[:SERVES_CUISINE]->(c);")
    lines.append(f"MATCH (o:Outlet {{outlet_id: {oid}}}), (m:MenuItem) WHERE m.item_id IN {json.dumps([m['item_id'] for m in T['MenuItem'] if m['outlet_id'] == oid])} CREATE (o)-[:SELLS]->(m);")
for f in friendships:
    lines.append(f"MATCH (a:Customer {{customer_id: {f['customer_id_1']}}}), (b:Customer {{customer_id: {f['customer_id_2']}}}) CREATE (a)-[:FRIENDS_WITH {{since: {date(f['since_date'])}}}]->(b);")
for f in favorites:
    lines.append(f"MATCH (c:Customer {{customer_id: {f['customer_id']}}}), (o:Outlet {{outlet_id: {f['outlet_id']}}}) CREATE (c)-[:FAVORITE {{added: {date(f['added_date'])}}}]->(o);")
for r in reviews:
    lines.append(f"MATCH (c:Customer {{customer_id: {r['customer_id']}}}), (o:Outlet {{outlet_id: {r['outlet_id']}}}) CREATE (c)-[:REVIEWED {{review_id: {r['review_id']}, rating: {r['rating']}, comment: {cy(r['comment'])}, date: {date(r['review_date'])}}}]->(o);")
for d in orders_docs:
    o = next(x for x in orders if x["order_id"] == d["_id"])
    lines.append(f"MATCH (c:Customer {{customer_id: {d['customer_id']}}}), (o:Outlet {{outlet_id: {d['outlet_id']}}}) CREATE (c)-[:ORDERED_FROM {{order_id: {d['_id']}, datetime: datetime(\"{o['order_datetime'].replace(' ', 'T')}\"), status: {cy(d['status'])}, total_amount: {d['total_amount']}}}]->(o);")
    for li in d["items"]:
        lines.append(f"MATCH (c:Customer {{customer_id: {d['customer_id']}}}), (m:MenuItem {{item_id: {li['item_id']}}}) CREATE (c)-[:BOUGHT {{order_id: {d['_id']}, quantity: {li['quantity']}, unit_price: {li['unit_price']}}}]->(m);")

OUT_NEO4J.mkdir(parents=True, exist_ok=True)
(OUT_NEO4J / "load_data.cypher").write_text("\n".join(lines) + "\n", encoding="utf-8")

# ---------------------------------------------------------------------------
# 6. Report
# ---------------------------------------------------------------------------
print("MongoDB collections:")
for name, docs in collections.items():
    print(f"  {name:10} {len(docs):3} documents")
print(f"  (menu items embedded in outlets: {sum(len(d['menu']) for d in outlets_docs)})")
print("Neo4j:")
print(f"  nodes: {len(vendor_ids)} Vendor, {len(cuisine_ids)} Cuisine, {len(outlet_ids)} Outlet, "
      f"{len(cust_ids)} Customer, {sum(len(d['menu']) for d in outlets_docs)} MenuItem")
print(f"  relationships: {len(friendships)} FRIENDS_WITH, {len(favorites)} FAVORITE, "
      f"{len(reviews)} REVIEWED, {len(orders_docs)} ORDERED_FROM, "
      f"{sum(len(d['items']) for d in orders_docs)} BOUGHT")
print("All references point inside the sample; all order totals match their lines.")
