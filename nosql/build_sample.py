"""Build the NoSQL sample (Milestone 6) from data.sql.

Writes:
  mongodb/01_load.js      mongosh script: 5 collections, 43 documents
  neo4j/01_load.cypher    Cypher script: same records as a graph

The sample is a connected slice of the MySQL data, so every reference
(customer -> order -> outlet -> vendor) points to a record that is also
in the sample:
  customers  195 (the Q21 example), 7 of their 9 friends, and 2 friends of friends
  outlets    7 outlets these customers use most; Big Shack LLC owns two of them
  vendors    the 6 vendors who own those outlets
  orders     10 orders by these customers at these outlets, including all 4
             orders customer 195 placed at them (one refunded, one cancelled)
  reviews    10 reviews by these customers of these outlets

Run from this folder:  python3 build_sample.py
Only the standard library is used.
"""
import collections
import json
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import sqlparse

HERE = Path(__file__).parent
DATA = HERE.parent / "data.sql"

CUSTOMERS = [195, 38, 261, 1094, 1237, 1267, 1869, 2450, 782, 2356]
OUTLETS = [17, 21, 27, 33, 45, 50, 57]
ORDERS = [217, 1753, 6366, 8471, 10659, 16396, 18673, 20339, 21141, 21170]
REVIEWS = [79, 462, 808, 865, 1378, 2024, 2311, 3004, 3613, 4367]

t = sqlparse.load(DATA)


def by_id(table, key):
    return {r[key]: r for r in t[table]}


cuisine = by_id("Cuisine", "cuisine_id")
location = by_id("Location", "location_id")
ingredient = by_id("Ingredient", "ingredient_id")
vendor = by_id("Vendor", "vendor_id")
customer = by_id("Customer", "customer_id")
outlet = by_id("Outlet", "outlet_id")
truck = by_id("FoodTruck", "outlet_id")
store = by_id("FixedStore", "outlet_id")
schedule = by_id("Schedule", "schedule_id")
promotion = by_id("Promotion", "promotion_id")
order = by_id("SalesOrder", "order_id")
payment = {p["order_id"]: p for p in t["Payment"]}
review = by_id("Review", "review_id")
item = by_id("MenuItem", "item_id")

# Outlet.avg_rating is set by an UPDATE at the end of data.sql (the parser
# reads only INSERTs): ROUND(AVG(rating), 2) over ALL reviews in MySQL.
_ratings = collections.defaultdict(list)
for r in t["Review"]:
    _ratings[r["outlet_id"]].append(r["rating"])
for oid, rs in _ratings.items():
    outlet[oid]["avg_rating"] = (Decimal(sum(rs)) / len(rs)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP)

menu = collections.defaultdict(list)
for m in t["MenuItem"]:
    menu[m["outlet_id"]].append(m)
recipe = collections.defaultdict(list)
for r in t["MenuItemIngredient"]:
    recipe[r["item_id"]].append(r)
lines = collections.defaultdict(list)
for oi in t["OrderItem"]:
    lines[oi["order_id"]].append(oi)

C, O = set(CUSTOMERS), set(OUTLETS)
VENDORS = sorted({outlet[o]["vendor_id"] for o in OUTLETS})
FRIENDS = sorted(
    (f["customer_id_1"], f["customer_id_2"], f["since_date"])
    for f in t["Friendship"]
    if f["customer_id_1"] in C and f["customer_id_2"] in C
)
FAVORITES = sorted(
    (f["customer_id"], f["outlet_id"], f["added_date"])
    for f in t["FavoriteOutlet"]
    if f["customer_id"] in C and f["outlet_id"] in O
)

# every order and review in the sample must stay inside the sample
for oid in ORDERS:
    assert order[oid]["customer_id"] in C
    assert schedule[order[oid]["schedule_id"]]["outlet_id"] in O
for rid in REVIEWS:
    assert review[rid]["customer_id"] in C and review[rid]["outlet_id"] in O


def line_total(oi):
    return (oi["quantity"] * oi["unit_price"]).quantize(Decimal("0.01"))


# =====================================================================
# MongoDB: documents as Python dicts, then printed as mongosh JavaScript
# =====================================================================
class Raw(str):
    """A JavaScript expression written as-is (NumberDecimal, ISODate)."""


def dec(x):
    return Raw(f'NumberDecimal("{x}")')


def date(d):
    return Raw(f'ISODate("{d}T00:00:00Z")')


def dt(s):
    return Raw(f'ISODate("{s.replace(" ", "T")}Z")')


def js(v, ind=0):
    pad, pad2 = "  " * ind, "  " * (ind + 1)
    if isinstance(v, Raw):
        return str(v)
    if isinstance(v, dict):
        if not v:
            return "{}"
        body = ",\n".join(f"{pad2}{k}: {js(x, ind + 1)}" for k, x in v.items())
        return "{\n" + body + "\n" + pad + "}"
    if isinstance(v, list):
        if not v:
            return "[]"
        if all(not isinstance(x, (dict, list)) for x in v):
            return "[" + ", ".join(js(x) for x in v) + "]"
        body = ",\n".join(pad2 + js(x, ind + 1) for x in v)
        return "[\n" + body + "\n" + pad + "]"
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    return json.dumps(v, ensure_ascii=False)


vendors_docs = []
for v in VENDORS:
    r = vendor[v]
    vendors_docs.append({
        "_id": v,
        "business_name": r["business_name"],
        "owner_name": r["owner_name"],
        "phone": r["phone"],
        "email": r["email"],
        "license_no": r["license_no"],
        "join_date": date(r["join_date"]),
        "status": r["status"],
        "outlet_ids": sorted(o for o in OUTLETS if outlet[o]["vendor_id"] == v),
    })

outlet_docs = []
for o in OUTLETS:
    r = outlet[o]
    doc = {
        "_id": o,
        "vendor_id": r["vendor_id"],
        "name": r["name"],
        "outlet_type": r["outlet_type"],
        "cuisine": cuisine[r["cuisine_id"]]["name"],
        "avg_rating": dec(r["avg_rating"]) if r["avg_rating"] is not None else None,
        "active_status": r["active_status"],
    }
    if o in truck:
        tr = truck[o]
        doc["truck"] = {"plate_no": tr["plate_no"],
                        "truck_length_ft": tr["truck_length_ft"],
                        "max_orders_per_hour": tr["max_orders_per_hour"]}
    else:
        st = store[o]
        doc["store"] = {"building_name": st["building_name"], "unit_no": st["unit_no"],
                        "seating_capacity": st["seating_capacity"],
                        "square_feet": st["square_feet"]}
    items = []
    for m in sorted(menu[o], key=lambda m: m["item_id"]):
        ings = sorted(recipe[m["item_id"]], key=lambda x: ingredient[x["ingredient_id"]]["name"])
        items.append({
            "item_id": m["item_id"],
            "item_name": m["item_name"],
            "category": m["category"],
            "price": dec(m["price"]),
            "is_vegetarian": bool(m["is_vegetarian"]),
            "is_available": bool(m["is_available"]),
            "allergens": sorted({ingredient[x["ingredient_id"]]["allergen"] for x in ings
                                 if ingredient[x["ingredient_id"]]["allergen"]}),
            "ingredients": [ingredient[x["ingredient_id"]]["name"] for x in ings],
        })
    doc["menu"] = items
    outlet_docs.append(doc)

customer_docs = []
for c in CUSTOMERS:
    r = customer[c]
    friends = [{"customer_id": b if a == c else a, "since": date(s)}
               for a, b, s in FRIENDS if c in (a, b)]
    customer_docs.append({
        "_id": c,
        "name": r["name"],
        "customer_type": r["customer_type"],
        "email": r["email"],
        "department": r["department"],
        "registration_date": date(r["registration_date"]),
        "friends": sorted(friends, key=lambda f: f["customer_id"]),
        "favorite_outlets": [{"outlet_id": oid, "added_date": date(d)}
                             for cid, oid, d in FAVORITES if cid == c],
    })

order_docs = []
for oid in ORDERS:
    r = order[oid]
    s = schedule[r["schedule_id"]]
    doc = {
        "_id": oid,
        "customer_id": r["customer_id"],
        "outlet_id": s["outlet_id"],
        "outlet_name": outlet[s["outlet_id"]]["name"],
        "service": {"schedule_id": s["schedule_id"],
                    "location": location[s["location_id"]]["name"],
                    "service_date": date(s["service_date"]),
                    "day_of_week": s["day_of_week"]},
        "order_datetime": dt(r["order_datetime"]),
        "payment_method": r["payment_method"],
        "status": r["status"],
        "total_amount": dec(r["total_amount"]),
    }
    if r["promotion_id"] is not None:
        p = promotion[r["promotion_id"]]
        doc["promotion"] = {"code": p["code"], "discount_pct": p["discount_pct"]}
    doc["items"] = [{
        "line_nr": oi["line_nr"],
        "item_id": oi["item_id"],
        "item_name": item[oi["item_id"]]["item_name"],
        "quantity": oi["quantity"],
        "unit_price": dec(oi["unit_price"]),
        "line_total": dec(line_total(oi)),
    } for oi in sorted(lines[oid], key=lambda x: x["line_nr"])]
    if oid in payment:
        p = payment[oid]
        doc["payment"] = {"amount": dec(p["amount"]), "tip_amount": dec(p["tip_amount"]),
                          "card_brand": p["card_brand"],
                          "transaction_ref": p["transaction_ref"],
                          "paid_at": dt(p["paid_at"]),
                          "payment_status": p["payment_status"]}
    order_docs.append(doc)

review_docs = [{
    "_id": rid,
    "customer_id": review[rid]["customer_id"],
    "outlet_id": review[rid]["outlet_id"],
    "rating": review[rid]["rating"],
    "comment": review[rid]["comment"],
    "review_date": date(review[rid]["review_date"]),
} for rid in REVIEWS]

collections_out = [("vendors", vendors_docs), ("outlets", outlet_docs),
                   ("customers", customer_docs), ("orders", order_docs),
                   ("reviews", review_docs)]

mongo = [
    "// =====================================================================",
    "// Husky Bites - Milestone 6: MongoDB implementation",
    "// 01_load.js: creates the husky_bites database with 5 collections.",
    "// Generated by build_sample.py from data.sql (do not edit by hand).",
    "//",
    "// Run:  mongosh --file 01_load.js",
    "//",
    "// Money is stored as NumberDecimal (Decimal128), never as a double,",
    "// the same rule as DECIMAL in MySQL. Dates are ISODate values.",
    "// =====================================================================",
    "",
    'db = db.getSiblingDB("husky_bites");',
    "db.dropDatabase();",
    "",
]
for name, docs in collections_out:
    mongo.append(f"// {name}: {len(docs)} documents")
    mongo.append(f"db.{name}.insertMany({js(docs)});")
    mongo.append("")
mongo += [
    "// Indexes for the fields the queries filter and join on",
    'db.orders.createIndex({ outlet_id: 1, status: 1 });',
    'db.orders.createIndex({ customer_id: 1 });',
    'db.orders.createIndex({ "items.item_id": 1 });',
    'db.reviews.createIndex({ outlet_id: 1 });',
    'db.outlets.createIndex({ vendor_id: 1 });',
    "",
    "// Check: one line per collection with its document count",
    'db.getCollectionNames().sort().forEach(c => print(c.padEnd(10), db[c].countDocuments()));',
    "",
]
(HERE / "mongodb").mkdir(exist_ok=True)
(HERE / "mongodb" / "01_load.js").write_text("\n".join(mongo), encoding="utf-8")


# =====================================================================
# Neo4j: the same records as nodes and relationships
# =====================================================================
def cy(v):
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, Decimal):
        return str(v)
    return json.dumps(v, ensure_ascii=False)


def props(d):
    return "{" + ", ".join(f"{k}: {cy(x)}" for k, x in d.items() if x is not None) + "}"


def cents(x):
    return int((x * 100).to_integral_value())


ordered_items = sorted({oi["item_id"] for oid in ORDERS for oi in lines[oid]})
used_cuisines = sorted({outlet[o]["cuisine_id"] for o in OUTLETS})

neo = [
    "// =====================================================================",
    "// Husky Bites - Milestone 6: Neo4j implementation",
    "// 01_load.cypher: builds the graph from the same sample as MongoDB.",
    "// Generated by build_sample.py from data.sql (do not edit by hand).",
    "//",
    "// Run:  cypher-shell -u neo4j -p <password> -f 01_load.cypher",
    "//",
    "// Neo4j has no exact decimal type, so money is stored as integer",
    "// cents (price_cents, total_cents) and divided by 100 only for display.",
    "// =====================================================================",
    "",
    "MATCH (n) DETACH DELETE n;",
    "",
    "CREATE CONSTRAINT customer_id IF NOT EXISTS FOR (c:Customer) REQUIRE c.customer_id IS UNIQUE;",
    "CREATE CONSTRAINT outlet_id   IF NOT EXISTS FOR (o:Outlet)   REQUIRE o.outlet_id   IS UNIQUE;",
    "CREATE CONSTRAINT vendor_id   IF NOT EXISTS FOR (v:Vendor)   REQUIRE v.vendor_id   IS UNIQUE;",
    "CREATE CONSTRAINT cuisine_id  IF NOT EXISTS FOR (c:Cuisine)  REQUIRE c.cuisine_id  IS UNIQUE;",
    "CREATE CONSTRAINT item_id     IF NOT EXISTS FOR (m:MenuItem) REQUIRE m.item_id     IS UNIQUE;",
    "CREATE CONSTRAINT order_id    IF NOT EXISTS FOR (o:Order)    REQUIRE o.order_id    IS UNIQUE;",
    "",
    f"// Nodes: {len(VENDORS)} Vendor, {len(used_cuisines)} Cuisine, {len(OUTLETS)} Outlet, "
    f"{len(CUSTOMERS)} Customer, {len(ORDERS)} Order, {len(ordered_items)} MenuItem",
]
for v in VENDORS:
    r = vendor[v]
    neo.append("CREATE (:Vendor " + props({"vendor_id": v, "business_name": r["business_name"],
                                            "owner_name": r["owner_name"], "status": r["status"]}) + ");")
for c in used_cuisines:
    neo.append("CREATE (:Cuisine " + props({"cuisine_id": c, "name": cuisine[c]["name"]}) + ");")
for o in OUTLETS:
    r = outlet[o]
    label = "FoodTruck" if r["outlet_type"] == "food truck" else "FixedStore"
    neo.append(f"CREATE (:Outlet:{label} " + props({"outlet_id": o, "name": r["name"],
                                                    "outlet_type": r["outlet_type"],
                                                    "active_status": r["active_status"]}) + ");")
for c in CUSTOMERS:
    r = customer[c]
    neo.append("CREATE (:Customer " + props({"customer_id": c, "name": r["name"],
                                              "customer_type": r["customer_type"],
                                              "department": r["department"]}) + ");")
for i in ordered_items:
    m = item[i]
    neo.append("CREATE (:MenuItem " + props({"item_id": i, "item_name": m["item_name"],
                                              "category": m["category"],
                                              "price_cents": cents(m["price"]),
                                              "is_vegetarian": bool(m["is_vegetarian"])}) + ");")
for oid in ORDERS:
    r = order[oid]
    neo.append("CREATE (:Order " + props({"order_id": oid,
                                           "order_datetime": r["order_datetime"].replace(" ", "T"),
                                           "status": r["status"],
                                           "total_cents": cents(r["total_amount"])}) + ");")

neo += ["", "// Relationships"]
for o in OUTLETS:
    r = outlet[o]
    neo.append(f"MATCH (v:Vendor {{vendor_id: {r['vendor_id']}}}), (o:Outlet {{outlet_id: {o}}}) "
               f"CREATE (v)-[:OWNS]->(o);")
    neo.append(f"MATCH (o:Outlet {{outlet_id: {o}}}), (c:Cuisine {{cuisine_id: {r['cuisine_id']}}}) "
               f"CREATE (o)-[:SERVES_CUISINE]->(c);")
for i in ordered_items:
    neo.append(f"MATCH (o:Outlet {{outlet_id: {item[i]['outlet_id']}}}), (m:MenuItem {{item_id: {i}}}) "
               f"CREATE (o)-[:SELLS]->(m);")
for a, b, s in FRIENDS:
    neo.append(f"MATCH (a:Customer {{customer_id: {a}}}), (b:Customer {{customer_id: {b}}}) "
               f"CREATE (a)-[:FRIENDS_WITH {{since: date({cy(s)})}}]->(b);")
for c, o, d in FAVORITES:
    neo.append(f"MATCH (c:Customer {{customer_id: {c}}}), (o:Outlet {{outlet_id: {o}}}) "
               f"CREATE (c)-[:FAVORITES {{added_date: date({cy(d)})}}]->(o);")
for rid in REVIEWS:
    r = review[rid]
    neo.append(f"MATCH (c:Customer {{customer_id: {r['customer_id']}}}), (o:Outlet {{outlet_id: {r['outlet_id']}}}) "
               f"CREATE (c)-[:REVIEWED {props({'review_id': rid, 'rating': r['rating'], 'comment': r['comment']})[:-1]}, "
               f"review_date: date({cy(r['review_date'])})}}]->(o);")
for oid in ORDERS:
    r = order[oid]
    o = schedule[r["schedule_id"]]["outlet_id"]
    neo.append(f"MATCH (c:Customer {{customer_id: {r['customer_id']}}}), (x:Order {{order_id: {oid}}}), "
               f"(o:Outlet {{outlet_id: {o}}}) CREATE (c)-[:PLACED]->(x)-[:AT]->(o);")
    for oi in sorted(lines[oid], key=lambda x: x["line_nr"]):
        neo.append(f"MATCH (x:Order {{order_id: {oid}}}), (m:MenuItem {{item_id: {oi['item_id']}}}) "
                   f"CREATE (x)-[:CONTAINS {{line_nr: {oi['line_nr']}, quantity: {oi['quantity']}, "
                   f"unit_price_cents: {cents(oi['unit_price'])}}}]->(m);")
neo += ["",
        "// Check: node counts per label",
        "MATCH (n) RETURN labels(n)[0] AS label, count(*) AS nodes ORDER BY label;",
        ""]
(HERE / "neo4j").mkdir(exist_ok=True)
(HERE / "neo4j" / "01_load.cypher").write_text("\n".join(neo), encoding="utf-8")

print("MongoDB:", ", ".join(f"{n} {len(d)}" for n, d in collections_out))
print(f"Neo4j:   {len(FRIENDS)} friendships, {len(FAVORITES)} favorites, "
      f"{len(ordered_items)} menu items ordered")
