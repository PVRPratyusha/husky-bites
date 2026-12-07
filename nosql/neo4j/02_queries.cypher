// =====================================================================
// Husky Bites - Milestone 6: Neo4j queries
// 02_queries.cypher: 4 queries on the graph built by 01_load.cypher.
//
// Run:  cypher-shell -u neo4j -p <password> -f 02_queries.cypher
// or paste one query at a time into Neo4j Browser (http://localhost:7474).
// Money is stored in cents and divided by 100.0 only for display.
// =====================================================================

// ---------------------------------------------------------------------
// N1. Customer: which outlets do my friends like that I have never
//     ordered from?  (MySQL: Q21, which needs a UNION for the two
//     friendship directions, 4 joins and a NOT EXISTS subquery.)
//
// Concept: FRIENDS_WITH is stored once, but the pattern -[:FRIENDS_WITH]-
// without an arrow matches it in both directions. "NOT EXISTS { ... }"
// is a pattern that must not exist in the graph.
// ---------------------------------------------------------------------
MATCH (me:Customer {customer_id: 195})-[:FRIENDS_WITH]-(f:Customer)-[:FAVORITES]->(o:Outlet)
WHERE o.active_status = 'active'
  AND NOT EXISTS { (me)-[:PLACED]->(:Order)-[:AT]->(o) }
MATCH (o)-[:SERVES_CUISINE]->(c:Cuisine)
RETURN o.name AS outlet, c.name AS cuisine,
       count(DISTINCT f) AS friends_who_favorite,
       collect(DISTINCT f.name) AS friends
ORDER BY friends_who_favorite DESC, outlet;

// ---------------------------------------------------------------------
// N2. Customer: "people you may know": customers two friendship steps
//     away from customer 195 who are not yet friends, with the mutual
//     friend who connects them.
//
// Concept: a variable-length path. *2 means exactly two hops; in SQL
// this is a self-join of Friendship with itself (and both directions).
// ---------------------------------------------------------------------
MATCH (me:Customer {customer_id: 195})-[:FRIENDS_WITH]-(mutual:Customer)-[:FRIENDS_WITH]-(fof:Customer)
WHERE fof <> me AND NOT (me)-[:FRIENDS_WITH]-(fof)
RETURN fof.name AS suggested_friend, fof.department AS department,
       collect(mutual.name) AS mutual_friends,
       fof.department = me.department AS same_department
ORDER BY suggested_friend;

// ---------------------------------------------------------------------
// N3. Customer: which dishes did my friends order that I have never
//     ordered? A dish recommendation that follows the friendship graph
//     into the orders.  Only completed orders count.
//
// Concept: one pattern walks 4 relationship types:
// Customer - Customer - Order - MenuItem - Outlet.
// ---------------------------------------------------------------------
MATCH (me:Customer {customer_id: 195})-[:FRIENDS_WITH]-(f:Customer)
      -[:PLACED]->(ord:Order {status: 'completed'})-[c:CONTAINS]->(m:MenuItem)
      <-[:SELLS]-(o:Outlet)
WHERE NOT EXISTS { (me)-[:PLACED]->(:Order)-[:CONTAINS]->(m) }
RETURN m.item_name AS dish, o.name AS outlet,
       m.price_cents / 100.0 AS price,
       sum(c.quantity) AS units_friends_bought,
       collect(DISTINCT f.name) AS friends
ORDER BY units_friends_bought DESC, dish
LIMIT 8;

// ---------------------------------------------------------------------
// N4. Vendor: for each vendor, its outlets, completed orders, revenue
//     and average review rating, in one graph walk.
//     (MySQL: v_vendor_performance; MongoDB: M2 + M3)
//
// Concept: OPTIONAL MATCH works like a LEFT JOIN, so an outlet without
// reviews or orders still appears. Each OPTIONAL MATCH is aggregated
// before the next one, so revenue is not multiplied by the number of
// reviews (the "fan-out" problem that also happens with SQL joins).
// A vendor whose outlets have no reviews gets a null rating instead of a
// division by zero (Big Shack LLC in this sample).
// ---------------------------------------------------------------------
MATCH (v:Vendor)-[:OWNS]->(o:Outlet)
OPTIONAL MATCH (o)<-[:AT]-(ord:Order {status: 'completed'})
WITH v, o, count(ord) AS orders, sum(ord.total_cents) AS cents
OPTIONAL MATCH (o)<-[r:REVIEWED]-(:Customer)
WITH v, o, orders, cents, avg(r.rating) AS rating, count(r) AS reviews
RETURN v.business_name AS vendor,
       collect(o.name) AS outlets,
       sum(orders) AS completed_orders,
       sum(cents) / 100.0 AS revenue,
       CASE WHEN sum(reviews) = 0 THEN null            // no reviews: no average
            ELSE round(sum(rating * reviews) / sum(reviews), 2) END AS avg_rating,
       sum(reviews) AS reviews
ORDER BY revenue DESC;
