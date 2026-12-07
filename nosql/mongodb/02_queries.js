// =====================================================================
// Husky Bites - Milestone 6: MongoDB queries
// 02_queries.js: 6 queries on the collections created by 01_load.js.
//
// Run:  mongosh --file 02_queries.js
// Each query starts with the business question it answers and the
// MySQL query (queries.sql) or dashboard feature it corresponds to.
// =====================================================================

db = db.getSiblingDB("husky_bites");

// Prints a result as an aligned text table. Decimal128 money values are
// printed with toString(), so they keep their exact two decimals.
function cell(v) {
  if (v === null || v === undefined) return "-";
  if (Array.isArray(v)) return v.length ? v.map(cell).join(", ") : "(none)";
  if (v instanceof Date) return v.toISOString().slice(0, 10);
  return v.toString();
}
// Text longer than WRAP characters (review comments) is wrapped at word
// boundaries onto extra lines, so the table stays narrow.
const WRAP = 44;
function wrap(s) {
  if (s.length <= WRAP) return [s];
  const out = [""];
  for (const word of s.split(" ")) {
    const cur = out[out.length - 1];
    if (cur && (cur + " " + word).length > WRAP) out.push(word);
    else out[out.length - 1] = cur ? cur + " " + word : word;
  }
  return out;
}
function show(title, cursor) {
  print("\n" + title + "\n" + "-".repeat(title.length));
  const rows = cursor.toArray();
  const cols = [...new Set(rows.flatMap(r => Object.keys(r)))];
  const cells = rows.map(r => cols.map(c => wrap(cell(r[c]))));
  const w = cols.map((c, i) => Math.max(c.length, ...cells.map(r => Math.max(...r[i].map(s => s.length)))));
  const line = vals => vals.map((v, i) => v.padEnd(w[i])).join("  ").trimEnd();
  print(line(cols));
  print(line(w.map(n => "-".repeat(n))));
  cells.forEach(r => {
    const height = Math.max(...r.map(parts => parts.length));
    for (let k = 0; k < height; k++) print(line(r.map(parts => parts[k] ?? "")));
  });
  print(`(${rows.length} rows)`);
}

// ---------------------------------------------------------------------
// M1. Customer: which vegetarian dishes (no drinks) can I eat if I am
//     allergic to dairy? Cheapest first.  (MySQL: Q17 allergen filter)
//
// Concept: the menu is EMBEDDED in each outlet, so $unwind turns one
// outlet document into one document per menu item; no join is needed.
// "allergens" is an array, and $nin tests that "dairy" is not in it.
// ---------------------------------------------------------------------
const avoid = "dairy";
show("M1. Vegetarian dishes without " + avoid,
  db.outlets.aggregate([
    { $match: { active_status: "active" } },
    { $unwind: "$menu" },
    { $match: { "menu.is_vegetarian": true,
                "menu.is_available": true,
                "menu.category": { $ne: "drink" },
                "menu.allergens": { $nin: [avoid] } } },
    { $project: { _id: 0, outlet: "$name", cuisine: "$cuisine",
                  item: "$menu.item_name", price: "$menu.price",
                  allergens: "$menu.allergens" } },
    { $sort: { price: 1, item: 1 } }
  ]));

// ---------------------------------------------------------------------
// M2. Vendor: revenue and completed orders per vendor, with the outlets
//     that earned it.  (MySQL: sp_vendor_report, v_vendor_performance)
//
// Concept: orders and vendors are separate collections, so $lookup
// joins them (like a LEFT JOIN). Order lines are embedded, so the
// order total is read directly; cancelled orders are filtered first.
// ---------------------------------------------------------------------
show("M2. Revenue per vendor (completed orders only)",
  db.orders.aggregate([
    { $match: { status: "completed" } },
    { $group: { _id: "$outlet_id",
                outlet: { $first: "$outlet_name" },
                orders: { $sum: 1 },
                revenue: { $sum: "$total_amount" } } },
    { $lookup: { from: "outlets", localField: "_id",
                 foreignField: "_id", as: "o" } },
    { $unwind: "$o" },
    { $group: { _id: "$o.vendor_id",
                orders: { $sum: "$orders" },
                revenue: { $sum: "$revenue" },
                outlets: { $push: "$outlet" } } },
    { $lookup: { from: "vendors", localField: "_id",
                 foreignField: "_id", as: "v" } },
    { $project: { _id: 0, vendor_id: "$_id",
                  vendor: { $first: "$v.business_name" },
                  orders: "$orders", revenue: "$revenue", outlets: "$outlets" } },
    { $sort: { revenue: -1 } }
  ]));

// ---------------------------------------------------------------------
// M3. Vendor: how is each outlet rated, and what did the worst review
//     say?  Lowest-rated first, so problems are at the top.
//     (MySQL: Q-ratings / dashboard "Ratings by outlet")
//
// avg_rating is computed from the sample reviews; stored_avg_all_reviews
// is Outlet.avg_rating copied from MySQL (all 4,500 reviews).
//
// Concept: reviews are REFERENCED (own collection), not embedded,
// because an outlet can collect thousands of them. $sort before
// $group lets $first pick the lowest-rated review of each outlet.
// ---------------------------------------------------------------------
show("M3. Average rating per outlet, with the worst comment",
  db.reviews.aggregate([
    { $sort: { rating: 1, review_date: -1 } },
    { $group: { _id: "$outlet_id",
                avg_rating: { $avg: "$rating" },
                reviews: { $sum: 1 },
                worst_rating: { $first: "$rating" },
                worst_comment: { $first: "$comment" } } },
    { $lookup: { from: "outlets", localField: "_id",
                 foreignField: "_id", as: "o" } },
    { $project: { _id: 0, outlet: { $first: "$o.name" },
                  avg_rating: { $round: ["$avg_rating", 2] },
                  reviews: "$reviews",
                  stored_avg_all_reviews: { $first: "$o.avg_rating" },
                  worst_rating: "$worst_rating",
                  worst_comment: "$worst_comment" } },
    { $sort: { avg_rating: 1, outlet: 1 } }
  ]));

// ---------------------------------------------------------------------
// M4. Vendor dashboard idea: for ONE outlet (the dashboard dropdown),
//     every menu item with units sold and the rating of the reviews
//     that mention it, plus a suggestion:
//       already unavailable            -> already off the menu
//       no completed sales             -> consider removing
//       reviews mentioning it avg < 3  -> check quality
//       otherwise                      -> keep
//
// Concept: $lookup with a pipeline (a correlated subquery). Reviews
// are linked to an OUTLET, not to a dish, so a review is matched to a
// dish when its comment contains the dish name ($regexMatch). That is
// an approximation, and reviews without a comment cannot be matched.
// ---------------------------------------------------------------------
const outletId = 21;
show("M4. Item analysis for outlet " + outletId,
  db.outlets.aggregate([
    { $match: { _id: outletId } },
    { $unwind: "$menu" },
    { $lookup: {
        from: "orders",
        let: { item: "$menu.item_id" },
        pipeline: [
          { $match: { status: "completed" } },
          { $unwind: "$items" },
          { $match: { $expr: { $eq: ["$items.item_id", "$$item"] } } },
          { $group: { _id: null,
                      units: { $sum: "$items.quantity" },
                      revenue: { $sum: "$items.line_total" } } }
        ],
        as: "sales" } },
    { $lookup: {
        from: "reviews",
        let: { outlet: "$_id", name: "$menu.item_name" },
        pipeline: [
          { $match: { $expr: { $and: [
              { $eq: ["$outlet_id", "$$outlet"] },
              { $regexMatch: { input: { $ifNull: ["$comment", ""] },
                               regex: "$$name", options: "i" } } ] } } },
          { $group: { _id: null, mentions: { $sum: 1 },
                      avg_rating: { $avg: "$rating" } } }
        ],
        as: "fb" } },
    { $project: {
        _id: 0,
        item: "$menu.item_name",
        on_menu: "$menu.is_available",
        price: "$menu.price",
        units_sold: { $ifNull: [{ $first: "$sales.units" }, 0] },
        revenue: { $ifNull: [{ $first: "$sales.revenue" }, NumberDecimal("0.00")] },
        review_mentions: { $ifNull: [{ $first: "$fb.mentions" }, 0] },
        review_avg: { $ifNull: [{ $first: "$fb.avg_rating" }, null] } } },
    { $addFields: {
        suggestion: { $switch: { branches: [
          { case: { $eq: ["$on_menu", false] },
            then: "already off the menu" },
          { case: { $eq: ["$units_sold", 0] },
            then: "no sales: consider removing" },
          { case: { $lt: [{ $ifNull: ["$review_avg", 5] }, 3] },
            then: "poor feedback: check quality" } ],
          default: "keep" } } } },
    { $sort: { units_sold: 1, item: 1 } }
  ]));

// ---------------------------------------------------------------------
// M5. Vendor acts on M4: retire an item that is still on the menu but
//     never sold (General Tso Chicken). This is a
//     SOFT delete (is_available = false), the same rule as in MySQL,
//     because the item may still appear in old orders.
//
// Concept: the positional operator "$" updates the one array element
// that matched "menu.item_id" in the filter. The query then shows the
// change and puts the value back, so the script can be rerun.
// ---------------------------------------------------------------------
const retire = db.outlets.updateOne(
  { _id: 21, "menu.item_name": "General Tso Chicken" },
  { $set: { "menu.$.is_available": false } });
print("\nM5. Soft-delete General Tso Chicken at outlet 21: " +
      `matched ${retire.matchedCount}, modified ${retire.modifiedCount}`);
show("M5. Menu of outlet 21 after the update",
  db.outlets.aggregate([
    { $match: { _id: 21 } },
    { $unwind: "$menu" },
    { $project: { _id: 0, item: "$menu.item_name",
                  is_available: "$menu.is_available" } }
  ]));
db.outlets.updateOne({ _id: 21, "menu.item_name": "General Tso Chicken" },
                     { $set: { "menu.$.is_available": true } });
print("(restored: General Tso Chicken is available again)");

// ---------------------------------------------------------------------
// M6. Vendor: which locations and times bring sales? Completed orders
//     and revenue by campus location, and by weekday and meal period.
//     (Proposal: "which locations, times and menu items bring sales";
//     MySQL: Q4 locations and meal periods, Q7 busiest days and hours,
//     which need joins from SalesOrder to Schedule and Location.)
//
// Concept: each order embeds a snapshot of where and when it was
// served (service.location, service.day_of_week), so no join to a
// schedule or location collection is needed. $hour reads the hour of
// order_datetime, and $switch turns it into a meal period. $facet runs
// two groupings over the same orders in one query.
// ---------------------------------------------------------------------
const m6 = db.orders.aggregate([
  { $match: { status: "completed" } },
  { $addFields: { period: { $switch: { branches: [
      { case: { $lt: [{ $hour: "$order_datetime" }, 11] }, then: "breakfast (before 11)" },
      { case: { $lt: [{ $hour: "$order_datetime" }, 15] }, then: "lunch (11-15)" },
      { case: { $lt: [{ $hour: "$order_datetime" }, 17] }, then: "afternoon (15-17)" } ],
      default: "dinner (17+)" } } } },
  { $facet: {
      by_location: [
        { $group: { _id: "$service.location", orders: { $sum: 1 },
                    revenue: { $sum: "$total_amount" },
                    outlets: { $addToSet: "$outlet_name" } } },
        { $sort: { revenue: -1 } },
        { $project: { _id: 0, location: "$_id", orders: "$orders",
                      revenue: "$revenue", outlets: "$outlets" } } ],
      by_time: [
        { $group: { _id: { day: "$service.day_of_week", period: "$period" },
                    orders: { $sum: 1 }, revenue: { $sum: "$total_amount" } } },
        { $sort: { revenue: -1 } },
        { $project: { _id: 0, day_of_week: "$_id.day", period: "$_id.period",
                      orders: "$orders", revenue: "$revenue" } } ] } }
]).toArray()[0];
show("M6a. Revenue by location (completed orders)", { toArray: () => m6.by_location });
show("M6b. Revenue by weekday and meal period", { toArray: () => m6.by_time });
