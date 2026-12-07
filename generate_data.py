"""
Husky Bites - random data generator (22 tables)
Writes data.sql (MySQL INSERT statements) into the current folder.
Run it from the husky_bites folder so data.sql lands next to schema.sql.

Run:  python3 generate_data.py         (Python 3.8+, standard library only)

The seed is fixed, so the same data set is produced every time.
MySQL is the single source of truth: the MongoDB and Neo4j versions of the
project are exported from this data, so all three databases hold the same
customers, outlets and orders.

Built-in patterns, so the analysis has something to find:
- customers have cuisine preferences shaped by their department, and most
  friendships are inside a department, so friends share tastes
  (useful for graph recommendations in Neo4j)
- campus events raise demand at their location, and trucks follow events
- promotions raise demand for their outlet while they run
- every vendor's supply cost is 45% to 110% of its sales, so most vendors
  make a profit and a few make a loss
- about 6% of older order lines were sold before a price increase
- review text mentions the dish that was ordered (text search in MongoDB)
- Thanksgiving break (Nov 25-29): most trucks stay home, fixed stores open
  short hours and close on Thanksgiving Day, and demand drops by half
- the football season ends before Thanksgiving; December has end-of-semester
  events (a concert, a festival and a capstone expo)
"""

import random
from bisect import bisect
from datetime import date, datetime, time, timedelta
from decimal import Decimal, ROUND_HALF_UP
from itertools import accumulate

SEED = 6700
random.seed(SEED)

START, END = date(2026, 9, 1), date(2026, 12, 10)
N_VENDORS, N_OUTLETS, N_CUSTOMERS = 40, 60, 2500
# Volumes keep the same orders and reviews per day as the first data set
# (20,000 orders and 4,500 reviews over the 74 days to Nov 13).
N_ORDERS, N_REVIEWS = 27300, 6100
THANKSGIVING = date(2026, 11, 26)
BREAK_START, BREAK_END = date(2026, 11, 25), date(2026, 11, 29)   # Thanksgiving break
OUT_FILE = "data.sql"
CENT = Decimal("0.01")


def money(x):
    return Decimal(str(x)).quantize(CENT, rounding=ROUND_HALF_UP)


def q(value):
    """Python value -> MySQL literal."""
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float, Decimal)):
        return str(value)
    if isinstance(value, datetime):
        return "'" + value.strftime("%Y-%m-%d %H:%M:%S") + "'"
    if isinstance(value, (date, time)):
        return "'" + value.isoformat() + "'"
    return "'" + str(value).replace("'", "''") + "'"


def days(start, end):
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)


def rand_date(start, end):
    return start + timedelta(days=random.randint(0, max(0, (end - start).days)))


def on_break(d):
    return BREAK_START <= d <= BREAK_END


class Picker:
    """Fast repeated weighted choice."""
    def __init__(self, items, weights):
        self.items, self.cum = list(items), list(accumulate(weights))

    def pick(self):
        return self.items[bisect(self.cum, random.random() * self.cum[-1])]


# =====================================================================
# Reference data
# =====================================================================
FIRST = ["Aarav", "Maya", "Liam", "Sofia", "Noah", "Priya", "Ethan", "Chloe", "Arjun", "Emma",
         "Lucas", "Ananya", "Mason", "Isabella", "Rohan", "Olivia", "Daniel", "Mei", "James", "Zara",
         "Leo", "Aisha", "Ryan", "Grace", "Kabir", "Hannah", "Omar", "Lily", "Vikram", "Ava",
         "Carlos", "Nina", "Samuel", "Ines", "Tyler", "Yuki", "Adam", "Fatima", "Jack", "Elena",
         "Dev", "Sarah", "Henry", "Riya", "Owen", "Julia", "Ishaan", "Mia", "Nathan", "Leah",
         "Kevin", "Sana", "Ben", "Clara", "Amir", "Ella", "Rahul", "Nora", "Jason", "Tara"]
LAST = ["Patel", "Smith", "Nguyen", "Garcia", "Kim", "Johnson", "Shah", "Brown", "Chen", "Lopez",
        "Reddy", "Miller", "Singh", "Davis", "Wang", "Martinez", "Iyer", "Wilson", "Park", "Clark",
        "Kumar", "Lewis", "Ali", "Walker", "Rao", "Hall", "Sato", "Young", "Mehta", "King",
        "Rossi", "Wright", "Das", "Scott", "Costa", "Green", "Joshi", "Baker", "Silva", "Adams",
        "Gupta", "Nelson", "Khan", "Hill", "Murphy", "Rivera", "Bose", "Campbell", "Sharma", "Turner"]
ACADEMIC_DEPTS = ["Engineering", "Computer Science", "Data Analytics Engineering", "Business",
                  "Economics", "Health Sciences", "Arts and Design", "Law", "Social Sciences",
                  "Science", "Nursing"]
STAFF_DEPTS = ["Administration", "Facilities", "Athletics", "Library", "Information Technology"]

# name, category, unit, cost per unit (USD), allergen
INGREDIENTS = [
    ("tomato", "produce", "kg", 3.20, None), ("onion", "produce", "kg", 1.80, None),
    ("avocado", "produce", "kg", 6.50, None), ("cilantro", "produce", "kg", 8.00, None),
    ("potato", "produce", "kg", 1.50, None), ("cabbage", "produce", "kg", 1.60, None),
    ("bell pepper", "produce", "kg", 4.20, None), ("mushroom", "produce", "kg", 7.00, None),
    ("spinach", "produce", "kg", 6.00, None), ("kale", "produce", "kg", 6.50, None),
    ("mango", "produce", "kg", 4.50, None), ("lime", "produce", "kg", 4.00, None),
    ("garlic", "produce", "kg", 7.50, None), ("ginger", "produce", "kg", 8.00, None),
    ("plantain", "produce", "kg", 2.80, None), ("corn", "produce", "kg", 2.50, None),
    ("cucumber", "produce", "kg", 2.60, None), ("carrot", "produce", "kg", 1.70, None),
    ("strawberry", "produce", "kg", 7.00, None), ("blueberry", "produce", "kg", 9.50, None),
    ("basil", "produce", "kg", 18.00, None), ("scallion", "produce", "kg", 5.50, None),
    ("chili pepper", "produce", "kg", 6.00, None), ("peas", "produce", "kg", 3.50, None),
    ("lettuce", "produce", "kg", 3.00, None), ("banana", "produce", "kg", 1.40, None),
    ("edamame", "produce", "kg", 6.00, "soy"), ("kimchi", "produce", "kg", 7.00, None),
    ("chicken breast", "meat and seafood", "kg", 9.00, None),
    ("ground beef", "meat and seafood", "kg", 10.00, None),
    ("beef sirloin", "meat and seafood", "kg", 16.00, None),
    ("pork shoulder", "meat and seafood", "kg", 8.00, None),
    ("ground pork", "meat and seafood", "kg", 8.50, None),
    ("lamb", "meat and seafood", "kg", 17.00, None), ("goat", "meat and seafood", "kg", 15.00, None),
    ("salmon", "meat and seafood", "kg", 22.00, "fish"),
    ("white fish", "meat and seafood", "kg", 14.00, "fish"),
    ("shrimp", "meat and seafood", "kg", 18.00, "shellfish"),
    ("bacon", "meat and seafood", "kg", 12.00, None), ("pepperoni", "meat and seafood", "kg", 14.00, None),
    ("hot dog sausage", "meat and seafood", "unit", 0.60, None),
    ("turkey", "meat and seafood", "kg", 13.00, None),
    ("cheddar cheese", "dairy and eggs", "kg", 10.00, "dairy"),
    ("mozzarella", "dairy and eggs", "kg", 9.00, "dairy"),
    ("parmesan", "dairy and eggs", "kg", 18.00, "dairy"),
    ("feta cheese", "dairy and eggs", "kg", 12.00, "dairy"),
    ("cream cheese", "dairy and eggs", "kg", 8.00, "dairy"),
    ("milk", "dairy and eggs", "liter", 1.10, "dairy"), ("butter", "dairy and eggs", "kg", 9.00, "dairy"),
    ("yogurt", "dairy and eggs", "kg", 4.00, "dairy"), ("paneer", "dairy and eggs", "kg", 11.00, "dairy"),
    ("cream", "dairy and eggs", "liter", 5.00, "dairy"),
    ("ice cream", "dairy and eggs", "liter", 6.00, "dairy"),
    ("eggs", "dairy and eggs", "unit", 0.30, "egg"),
    ("flour tortilla", "bakery", "unit", 0.35, "gluten"), ("corn tortilla", "bakery", "unit", 0.15, None),
    ("burger bun", "bakery", "unit", 0.45, "gluten"), ("hot dog bun", "bakery", "unit", 0.35, "gluten"),
    ("pita bread", "bakery", "unit", 0.50, "gluten"), ("bagel", "bakery", "unit", 0.60, "gluten"),
    ("sandwich bread", "bakery", "unit", 0.25, "gluten"), ("baguette", "bakery", "unit", 1.20, "gluten"),
    ("croissant", "bakery", "unit", 0.90, "gluten"), ("pizza dough", "bakery", "kg", 3.00, "gluten"),
    ("phyllo dough", "bakery", "kg", 8.00, "gluten"),
    ("rice", "dry goods", "kg", 2.20, None), ("sushi rice", "dry goods", "kg", 4.00, None),
    ("pasta", "dry goods", "kg", 2.50, "gluten"), ("rice noodles", "dry goods", "kg", 4.00, None),
    ("wheat noodles", "dry goods", "kg", 3.50, "gluten"),
    ("all-purpose flour", "dry goods", "kg", 1.20, "gluten"),
    ("pancake mix", "dry goods", "kg", 3.00, "gluten"), ("bulgur", "dry goods", "kg", 3.50, "gluten"),
    ("granola", "dry goods", "kg", 7.00, "gluten"), ("black beans", "dry goods", "kg", 2.80, None),
    ("kidney beans", "dry goods", "kg", 2.80, None), ("chickpeas", "dry goods", "kg", 2.60, None),
    ("lentils", "dry goods", "kg", 2.40, None), ("tofu", "dry goods", "kg", 4.50, "soy"),
    ("peanuts", "dry goods", "kg", 6.00, "peanut"), ("walnuts", "dry goods", "kg", 14.00, "tree nut"),
    ("cashews", "dry goods", "kg", 16.00, "tree nut"), ("sesame seeds", "dry goods", "kg", 9.00, "sesame"),
    ("coconut milk", "dry goods", "liter", 4.00, None), ("sugar", "dry goods", "kg", 1.30, None),
    ("cooking oil", "dry goods", "liter", 3.00, None), ("chocolate", "dry goods", "kg", 12.00, "dairy"),
    ("hazelnut spread", "dry goods", "kg", 11.00, "tree nut"), ("rice cakes", "dry goods", "kg", 6.00, None),
    ("seaweed", "dry goods", "unit", 0.20, None), ("tapioca pearls", "dry goods", "kg", 5.00, None),
    ("cocoa powder", "dry goods", "kg", 10.00, None),
    ("curry spice mix", "spices and sauces", "kg", 15.00, None),
    ("curry paste", "spices and sauces", "kg", 12.00, None),
    ("chili powder", "spices and sauces", "kg", 14.00, None),
    ("cumin", "spices and sauces", "kg", 16.00, None), ("cinnamon", "spices and sauces", "kg", 18.00, None),
    ("salt", "spices and sauces", "kg", 1.00, None), ("jerk seasoning", "spices and sauces", "kg", 15.00, None),
    ("soy sauce", "spices and sauces", "liter", 4.00, "soy"),
    ("teriyaki sauce", "spices and sauces", "liter", 6.00, "soy"),
    ("miso paste", "spices and sauces", "kg", 9.00, "soy"),
    ("gochujang", "spices and sauces", "kg", 10.00, "soy"),
    ("fish sauce", "spices and sauces", "liter", 6.00, "fish"),
    ("tahini", "spices and sauces", "kg", 10.00, "sesame"),
    ("pesto", "spices and sauces", "kg", 16.00, "tree nut"),
    ("marinara sauce", "spices and sauces", "kg", 4.00, None),
    ("bbq sauce", "spices and sauces", "kg", 5.00, None), ("salsa", "spices and sauces", "kg", 5.00, None),
    ("mayonnaise", "spices and sauces", "kg", 5.00, "egg"),
    ("maple syrup", "spices and sauces", "liter", 14.00, None),
    ("honey", "spices and sauces", "kg", 10.00, None),
    ("coffee beans", "beverages", "kg", 20.00, None), ("black tea", "beverages", "kg", 25.00, None),
    ("matcha powder", "beverages", "kg", 60.00, None), ("chai concentrate", "beverages", "liter", 8.00, None),
    ("soda syrup", "beverages", "liter", 6.00, None), ("bottled water", "beverages", "unit", 0.40, None),
    ("hibiscus flowers", "beverages", "kg", 20.00, None),
]
ING_ID = {name: i for i, (name, *_rest) in enumerate(INGREDIENTS, start=1)}
ING_BY_ID = {i: row for i, row in enumerate(INGREDIENTS, start=1)}

# cuisine name, description, [(item, category, min price, max price, vegetarian, recipe)]
CUISINES = [
    ("Mexican", "Tacos, burritos and bowls", [
        ("Chicken Burrito", "entree", 9, 12, False, "flour tortilla, chicken breast, rice, black beans, cheddar cheese, salsa"),
        ("Veggie Burrito", "entree", 8, 11, True, "flour tortilla, rice, black beans, bell pepper, cheddar cheese, salsa"),
        ("Carnitas Tacos", "entree", 8, 11, False, "corn tortilla, pork shoulder, onion, cilantro, lime"),
        ("Fish Tacos", "entree", 9, 12, False, "corn tortilla, white fish, cabbage, lime, salsa"),
        ("Black Bean Bowl", "entree", 8, 11, True, "rice, black beans, corn, avocado, salsa"),
        ("Quesadilla", "entree", 7, 10, True, "flour tortilla, cheddar cheese, bell pepper, onion"),
        ("Chips and Guacamole", "side", 4, 6, True, "corn tortilla, avocado, lime, onion, cilantro"),
        ("Elote", "side", 4, 6, True, "corn, mayonnaise, chili powder, parmesan"),
        ("Churros", "dessert", 4, 6, True, "all-purpose flour, sugar, cinnamon, cooking oil")]),
    ("Indian", "Curries, wraps and rice bowls", [
        ("Chicken Tikka Masala", "entree", 11, 14, False, "chicken breast, cream, tomato, curry spice mix, rice"),
        ("Paneer Butter Masala", "entree", 10, 13, True, "paneer, butter, tomato, cream, curry spice mix"),
        ("Chana Masala", "entree", 9, 12, True, "chickpeas, tomato, onion, curry spice mix, rice"),
        ("Lamb Biryani", "entree", 12, 15, False, "lamb, rice, onion, yogurt, curry spice mix"),
        ("Masala Dosa", "entree", 9, 12, True, "rice, lentils, potato, curry spice mix"),
        ("Samosa (2 pcs)", "side", 4, 6, True, "all-purpose flour, potato, peas, cumin, cooking oil"),
        ("Garlic Naan", "side", 3, 4, True, "all-purpose flour, yogurt, garlic, butter"),
        ("Mango Lassi", "drink", 4, 5, True, "mango, yogurt, sugar"),
        ("Gulab Jamun", "dessert", 4, 5, True, "milk, all-purpose flour, sugar")]),
    ("Chinese", "Noodles, dumplings and stir fry", [
        ("General Tso Chicken", "entree", 10, 13, False, "chicken breast, soy sauce, sugar, chili pepper, rice"),
        ("Beef Lo Mein", "entree", 10, 13, False, "wheat noodles, beef sirloin, soy sauce, cabbage, carrot"),
        ("Vegetable Fried Rice", "entree", 8, 11, True, "rice, eggs, carrot, scallion, soy sauce"),
        ("Kung Pao Tofu", "entree", 9, 12, True, "tofu, peanuts, chili pepper, soy sauce, bell pepper"),
        ("Pork Dumplings", "side", 6, 8, False, "all-purpose flour, ground pork, cabbage, ginger, soy sauce"),
        ("Spring Rolls", "side", 4, 6, True, "all-purpose flour, cabbage, carrot, cooking oil"),
        ("Hot and Sour Soup", "side", 4, 6, True, "tofu, mushroom, eggs, soy sauce"),
        ("Bubble Tea", "drink", 5, 7, True, "black tea, milk, tapioca pearls, sugar")]),
    ("Italian", "Pasta, pizza and paninis", [
        ("Margherita Pizza Slice", "entree", 4, 6, True, "pizza dough, mozzarella, tomato, basil"),
        ("Pepperoni Pizza Slice", "entree", 4, 6, False, "pizza dough, mozzarella, tomato, pepperoni"),
        ("Chicken Pesto Panini", "entree", 9, 12, False, "baguette, chicken breast, pesto, mozzarella"),
        ("Penne Alfredo", "entree", 10, 13, True, "pasta, cream, parmesan, butter"),
        ("Spaghetti Meatballs", "entree", 11, 14, False, "pasta, ground beef, marinara sauce, parmesan"),
        ("Caprese Salad", "side", 7, 9, True, "mozzarella, tomato, basil"),
        ("Garlic Knots", "side", 4, 6, True, "pizza dough, garlic, butter, parmesan"),
        ("Tiramisu", "dessert", 5, 7, True, "cream cheese, coffee beans, eggs, sugar, cocoa powder, all-purpose flour")]),
    ("American", "Burgers, fries and sandwiches", [
        ("Classic Cheeseburger", "entree", 9, 12, False, "burger bun, ground beef, cheddar cheese, lettuce, tomato"),
        ("Veggie Burger", "entree", 9, 12, True, "burger bun, black beans, lettuce, tomato, mayonnaise"),
        ("Grilled Chicken Sandwich", "entree", 9, 12, False, "burger bun, chicken breast, lettuce, mayonnaise"),
        ("BBQ Pulled Pork", "entree", 10, 13, False, "burger bun, pork shoulder, bbq sauce, cabbage"),
        ("Hot Dog", "entree", 5, 7, False, "hot dog bun, hot dog sausage, onion"),
        ("French Fries", "side", 3, 5, True, "potato, cooking oil, salt"),
        ("Onion Rings", "side", 4, 6, True, "onion, all-purpose flour, cooking oil"),
        ("Milkshake", "drink", 5, 7, True, "ice cream, milk, sugar")]),
    ("Mediterranean", "Falafel, shawarma and bowls", [
        ("Falafel Wrap", "entree", 8, 11, True, "pita bread, chickpeas, tahini, lettuce, tomato"),
        ("Chicken Shawarma", "entree", 10, 13, False, "pita bread, chicken breast, garlic, yogurt, cucumber"),
        ("Lamb Gyro", "entree", 10, 13, False, "pita bread, lamb, yogurt, cucumber, onion"),
        ("Hummus Bowl", "entree", 9, 12, True, "chickpeas, tahini, rice, cucumber, tomato"),
        ("Greek Salad", "side", 7, 9, True, "cucumber, tomato, feta cheese, onion, cooking oil"),
        ("Pita and Hummus", "side", 4, 6, True, "pita bread, chickpeas, tahini, garlic"),
        ("Baklava", "dessert", 4, 5, True, "phyllo dough, walnuts, honey, butter")]),
    ("Japanese", "Sushi, ramen and rice bowls", [
        ("Salmon Sushi Roll", "entree", 9, 13, False, "sushi rice, salmon, seaweed, cucumber"),
        ("Avocado Roll", "entree", 7, 9, True, "sushi rice, avocado, seaweed"),
        ("Tonkotsu Ramen", "entree", 12, 15, False, "wheat noodles, pork shoulder, eggs, scallion, soy sauce"),
        ("Teriyaki Chicken Bowl", "entree", 10, 13, False, "rice, chicken breast, teriyaki sauce, scallion"),
        ("Vegetable Tempura", "side", 6, 8, True, "all-purpose flour, eggs, carrot, mushroom, cooking oil"),
        ("Edamame", "side", 4, 5, True, "edamame, salt"),
        ("Miso Soup", "side", 3, 4, True, "miso paste, tofu, seaweed, scallion"),
        ("Matcha Latte", "drink", 5, 6, True, "matcha powder, milk, sugar")]),
    ("Thai", "Curries, noodles and rice", [
        ("Pad Thai", "entree", 10, 13, False, "rice noodles, shrimp, eggs, peanuts, fish sauce"),
        ("Green Curry Chicken", "entree", 11, 14, False, "chicken breast, coconut milk, curry paste, bell pepper, rice"),
        ("Tofu Red Curry", "entree", 10, 13, True, "tofu, coconut milk, curry paste, rice"),
        ("Basil Fried Rice", "entree", 10, 12, False, "rice, chicken breast, basil, chili pepper, soy sauce"),
        ("Fresh Rolls", "side", 5, 7, True, "rice noodles, lettuce, carrot, peanuts"),
        ("Thai Iced Tea", "drink", 4, 5, True, "black tea, milk, sugar"),
        ("Mango Sticky Rice", "dessert", 6, 7, True, "rice, mango, coconut milk, sugar")]),
    ("Korean", "BBQ bowls and street food", [
        ("Bulgogi Bowl", "entree", 11, 14, False, "beef sirloin, rice, soy sauce, sesame seeds, scallion"),
        ("Bibimbap", "entree", 10, 13, True, "rice, eggs, spinach, carrot, gochujang, mushroom"),
        ("Korean Fried Chicken", "entree", 11, 14, False, "chicken breast, all-purpose flour, gochujang, cooking oil"),
        ("Kimchi Fried Rice", "entree", 9, 12, False, "rice, kimchi, bacon, eggs"),
        ("Tteokbokki", "side", 6, 8, True, "rice cakes, gochujang, scallion"),
        ("Kimbap", "side", 6, 8, False, "rice, seaweed, ground beef, carrot, eggs, spinach"),
        ("Hotteok", "dessert", 4, 5, True, "all-purpose flour, sugar, cinnamon, peanuts")]),
    ("Vegan", "Plant-based bowls and wraps", [
        ("Buddha Bowl", "entree", 10, 13, True, "rice, chickpeas, kale, avocado, tahini"),
        ("Tofu Banh Mi", "entree", 9, 11, True, "baguette, tofu, carrot, cilantro, cucumber"),
        ("Lentil Soup", "side", 5, 7, True, "lentils, carrot, onion, cumin"),
        ("Vegan Mac and Cheese", "entree", 9, 11, True, "pasta, coconut milk, cashews"),
        ("Kale Caesar", "side", 7, 9, True, "kale, sandwich bread, tahini, lime"),
        ("Green Smoothie", "drink", 6, 8, True, "spinach, mango, banana"),
        ("Vegan Brownie", "dessert", 3, 5, True, "all-purpose flour, cocoa powder, sugar, cooking oil")]),
    ("Breakfast", "Bagels, eggs and pastries", [
        ("Egg and Cheese Bagel", "entree", 5, 7, True, "bagel, eggs, cheddar cheese"),
        ("Bacon Egg Sandwich", "entree", 6, 8, False, "sandwich bread, bacon, eggs, cheddar cheese"),
        ("Avocado Toast", "entree", 7, 9, True, "sandwich bread, avocado, tomato, salt"),
        ("Pancake Stack", "entree", 7, 9, True, "pancake mix, eggs, milk, maple syrup, butter"),
        ("Yogurt Parfait", "side", 4, 6, True, "yogurt, blueberry, granola, honey"),
        ("Blueberry Muffin", "dessert", 3, 4, True, "all-purpose flour, blueberry, eggs, sugar, butter"),
        ("Butter Croissant", "side", 3, 4, True, "croissant")]),
    ("Coffee and Bakery", "Coffee, tea and baked goods", [
        ("Latte", "drink", 4, 6, True, "coffee beans, milk"),
        ("Cold Brew", "drink", 4, 5, True, "coffee beans"),
        ("Cappuccino", "drink", 4, 6, True, "coffee beans, milk"),
        ("Chai Latte", "drink", 4, 6, True, "chai concentrate, milk"),
        ("Chocolate Chip Cookie", "dessert", 2, 3, True, "all-purpose flour, chocolate, butter, sugar, eggs"),
        ("Cinnamon Roll", "dessert", 3, 5, True, "all-purpose flour, cinnamon, sugar, butter, cream cheese"),
        ("Turkey Pesto Sandwich", "entree", 8, 10, False, "baguette, turkey, pesto, mozzarella")]),
    ("Caribbean", "Jerk chicken and island plates", [
        ("Jerk Chicken Plate", "entree", 11, 14, False, "chicken breast, jerk seasoning, rice, kidney beans"),
        ("Curry Goat", "entree", 12, 15, False, "goat, curry spice mix, potato, rice"),
        ("Veggie Roti", "entree", 9, 11, True, "all-purpose flour, potato, chickpeas, curry spice mix"),
        ("Rice and Peas", "side", 4, 5, True, "rice, kidney beans, coconut milk"),
        ("Fried Plantains", "side", 4, 5, True, "plantain, cooking oil"),
        ("Sorrel Drink", "drink", 3, 4, True, "hibiscus flowers, ginger, sugar")]),
    ("Middle Eastern", "Kebabs and rice plates", [
        ("Chicken Kebab Plate", "entree", 11, 14, False, "chicken breast, rice, yogurt, onion, cumin"),
        ("Beef Kofta", "entree", 11, 14, False, "ground beef, onion, cumin, pita bread"),
        ("Mujadara", "entree", 9, 11, True, "lentils, rice, onion"),
        ("Tabbouleh", "side", 5, 7, True, "bulgur, tomato, cucumber, lime, cilantro"),
        ("Fattoush", "side", 6, 8, True, "lettuce, tomato, cucumber, pita bread"),
        ("Knafeh", "dessert", 5, 6, True, "phyllo dough, mozzarella, sugar, walnuts")]),
    ("Desserts", "Ice cream, crepes and sweets", [
        ("Nutella Crepe", "dessert", 6, 8, True, "pancake mix, hazelnut spread, eggs, milk"),
        ("Strawberry Crepe", "dessert", 6, 8, True, "pancake mix, strawberry, eggs, milk, cream"),
        ("Ice Cream Cup", "dessert", 4, 6, True, "ice cream"),
        ("Waffle Sundae", "dessert", 7, 9, True, "pancake mix, ice cream, chocolate, strawberry"),
        ("Hot Chocolate", "drink", 3, 5, True, "cocoa powder, milk, sugar")]),
]
DRINKS = [("Bottled Water", "drink", 1.5, 2, True, "bottled water"),
          ("Soda", "drink", 2, 2.5, True, "soda syrup"),
          ("Iced Tea", "drink", 2.5, 3.5, True, "black tea, sugar, lime")]

# quantity per serving by unit (kg / liter ranges), "unit" items use 1 or 2
SERVING = {"meat and seafood": (0.10, 0.20), "produce": (0.02, 0.10), "dairy and eggs": (0.03, 0.12),
           "bakery": (0.08, 0.15), "dry goods": (0.04, 0.12), "spices and sauces": (0.005, 0.03),
           "beverages": (0.015, 0.04)}
MEAT_FISH = {"meat and seafood"}

LOCATIONS = [
    ("Library Quad", "Central"), ("Engineering Plaza", "North Campus"),
    ("Science Center Lawn", "North Campus"), ("Student Center Patio", "Central"),
    ("Athletics Complex Gate", "West Campus"), ("Business School Courtyard", "East Campus"),
    ("Health Sciences Walk", "South Campus"), ("Arts Building Steps", "East Campus"),
    ("Residence Hall Green", "West Campus"), ("Main Gate", "Central"),
    ("Innovation Hub Entrance", "North Campus"), ("Law School Terrace", "East Campus"),
    ("Music Hall Plaza", "South Campus"), ("Rec Center Lot", "West Campus"),
    ("Medical Campus Corner", "South Campus"), ("Dining Commons Front", "Central"),
    ("Transit Stop Plaza", "South Campus"), ("Research Tower Lot", "North Campus"),
    ("Chapel Lawn", "East Campus"), ("West Garage Lot", "West Campus"),
    ("East Fountain", "East Campus"), ("Bookstore Plaza", "Central"),
    ("Computer Science Courtyard", "North Campus"), ("Nursing Building Walk", "South Campus"),
    ("Stadium Concourse", "West Campus"),
]
FIXED_STORE_SITES = {4: "Student Center", 16: "Dining Commons", 1: "Central Library",
                     22: "Bookstore Building", 11: "Innovation Hub"}

BRAND_A = ["Husky", "Campus", "Golden", "Urban", "Lucky", "Rolling", "Sunny", "Spicy", "Fresh",
           "Happy", "Little", "Big", "Blue", "Red", "Green", "Street", "Corner", "Midnight"]
BRAND_B = ["Kitchen", "Grill", "Bites", "Eats", "Wok", "Cantina", "Bowl", "Spoon", "Table",
           "Express", "Pantry", "Fork", "Oven", "Cart", "Bistro", "Shack"]

SUPPLIER_TYPES = {  # supplier type -> ingredient categories it sells
    "produce wholesaler": ["produce"], "meat and seafood distributor": ["meat and seafood"],
    "dairy farm": ["dairy and eggs"], "bakery supplier": ["bakery"],
    "dry goods wholesaler": ["dry goods", "spices and sauces"],
    "beverage distributor": ["beverages"],
}
REGIONS = ["Boston", "Greater Boston", "New England", "Northeast", "National"]

REVIEW_TEXT = {
    "good": (["delicious", "amazing", "perfectly seasoned", "fresh and tasty", "really good"],
             ["Super quick service.", "Great value for the price.", "Friendly staff.",
              "Big portions.", "Will definitely come back.", "Best spot near my classes."]),
    "mid": (["okay", "decent", "a bit bland", "fine but nothing special"],
            ["The line was long.", "A little pricey.", "Portions could be bigger.",
             "Service was slow at lunch."]),
    "bad": (["cold", "too salty", "overcooked", "disappointing", "soggy"],
            ["Waited over 20 minutes.", "Way too expensive.", "My order was wrong.",
             "Would not recommend."]),
}

rows = {}

# =====================================================================
# Cuisine, Location, Ingredient
# =====================================================================
rows["Cuisine"] = [(i, c[0], c[1]) for i, c in enumerate(CUISINES, start=1)]

rows["Location"] = []
for i, (name, area) in enumerate(LOCATIONS, start=1):
    zone = "fixed store site" if i in FIXED_STORE_SITES else random.choice(
        ["food truck zone", "plaza", "building entrance", "parking lot"])
    rows["Location"].append((i, name, area, round(random.uniform(42.3355, 42.3425), 6),
                             round(random.uniform(-71.0950, -71.0850), 6), zone))
loc_popularity = {i: random.uniform(0.5, 2.0) for i in range(1, len(LOCATIONS) + 1)}
truck_locations = [i for i in range(1, len(LOCATIONS) + 1) if i not in FIXED_STORE_SITES]

rows["Ingredient"] = [(i, n, c, u, money(cost), a) for i, (n, c, u, cost, a) in ING_BY_ID.items()]

# =====================================================================
# Vendor, Outlet, FoodTruck, FixedStore
# =====================================================================
rows["Vendor"], brands, used = [], {}, set()
for v in range(1, N_VENDORS + 1):
    while True:
        brand = f"{random.choice(BRAND_A)} {random.choice(BRAND_B)}"
        if brand not in used:
            used.add(brand)
            break
    brands[v] = brand
    rows["Vendor"].append([v, brand + " LLC", f"{random.choice(FIRST)} {random.choice(LAST)}",
                           f"617-{random.randint(200, 999)}-{random.randint(1000, 9999)}",
                           brand.lower().replace(" ", "") + "@huskybites-vendors.com",
                           f"BOS-FV-{2020 + v % 7}-{1000 + v}",
                           rand_date(date(2020, 1, 1), date(2026, 8, 15)), "active"])

vendor_cuisine = {v: random.randint(1, len(CUISINES)) for v in range(1, N_VENDORS + 1)}
outlet_vendor = {o: o for o in range(1, N_VENDORS + 1)}          # every vendor owns >= 1 outlet
for o in range(N_VENDORS + 1, N_OUTLETS + 1):
    outlet_vendor[o] = random.randint(1, N_VENDORS)
outlets_of_vendor = {}
for o, v in outlet_vendor.items():
    outlets_of_vendor.setdefault(v, []).append(o)

fixed_outlets = sorted(random.sample(range(1, N_OUTLETS + 1), len(FIXED_STORE_SITES)))
fixed_site = dict(zip(fixed_outlets, FIXED_STORE_SITES))
single = [v for v, os_ in outlets_of_vendor.items() if len(os_) == 1 and os_[0] not in fixed_outlets]
retired_vendors = random.sample(single, 4)
for k, v in enumerate(retired_vendors):
    rows["Vendor"][v - 1][7] = "suspended" if k == 0 else "inactive"
inactive_outlets = {outlets_of_vendor[v][0] for v in retired_vendors}

rows["Outlet"], rows["FoodTruck"], rows["FixedStore"] = [], [], []
outlet_cuisine, outlet_popularity, outlet_quality, counter = {}, {}, {}, {}
plates = set()
for o in range(1, N_OUTLETS + 1):
    v = outlet_vendor[o]
    cuisine = vendor_cuisine[v] if random.random() < 0.8 else random.randint(1, len(CUISINES))
    outlet_cuisine[o] = cuisine
    is_fixed = o in fixed_outlets
    counter[v] = counter.get(v, 0) + 1
    name = f"{brands[v]} {'Cafe' if is_fixed else 'Truck'}" + \
           (f" {counter[v]}" if len(outlets_of_vendor[v]) > 1 else "")
    outlet_popularity[o] = random.uniform(0.4, 2.0) * (2.5 if is_fixed else 1)
    outlet_quality[o] = random.uniform(2.6, 4.8)
    rows["Outlet"].append((o, v, cuisine, name, "fixed store" if is_fixed else "food truck", None,
                           "inactive" if o in inactive_outlets else "active"))
    if is_fixed:
        site = fixed_site[o]
        rows["FixedStore"].append((o, FIXED_STORE_SITES[site], f"G-{random.randint(10, 40)}",
                                   random.choice([0, 12, 20, 30, 40, 60]), random.randint(400, 1800)))
    else:
        while True:
            plate = f"MA-FT-{random.randint(1000, 9999)}"
            if plate not in plates:
                plates.add(plate)
                break
        rows["FoodTruck"].append((o, plate, random.choice([14, 16, 18, 20, 22, 24, 26]),
                                  random.randint(8, 20)))

# =====================================================================
# MenuItem and MenuItemIngredient
# =====================================================================
# Recipe amounts are set once per dish, then scaled so that the food cost of
# a serving is a realistic 18% to 38% of the dish's typical menu price.
MULTI_UNIT = {"eggs", "seaweed", "corn tortilla"}
serving_qty = {}
for (name, cat, lo, hi, veg, recipe) in [d for c in CUISINES for d in c[2]] + DRINKS:
    ings = [ING_ID[x.strip()] for x in recipe.split(",")]          # KeyError = recipe typo
    for iid in ings:
        assert not (veg and ING_BY_ID[iid][1] in MEAT_FISH), f"{name} is vegetarian but uses meat/fish"
    raw = {}
    for iid in ings:
        _, icat, unit, _, _ = ING_BY_ID[iid]
        if unit == "unit":
            raw[iid] = random.choice([1, 2]) if ING_BY_ID[iid][0] in MULTI_UNIT else 1
        else:
            raw[iid] = random.uniform(*SERVING[icat])
    unit_part = sum(raw[i] * ING_BY_ID[i][3] for i in ings if ING_BY_ID[i][2] == "unit")
    bulk_part = sum(raw[i] * ING_BY_ID[i][3] for i in ings if ING_BY_ID[i][2] != "unit")
    target = random.uniform(0.18, 0.38) * (lo + hi) / 2
    scale = min(2.0, max(0.15, (target - unit_part) / bulk_part)) if bulk_part else 1
    for iid in ings:
        amount = raw[iid] if ING_BY_ID[iid][2] == "unit" else max(0.002, raw[iid] * scale)
        serving_qty[(name, iid)] = Decimal(str(round(amount, 3)))

rows["MenuItem"], rows["MenuItemIngredient"] = [], []
items_of_outlet, item_price, item_name = {}, {}, {}
item_id = 0
for o in range(1, N_OUTLETS + 1):
    pool = CUISINES[outlet_cuisine[o] - 1][2]
    chosen = random.sample(pool, random.randint(max(4, len(pool) - 3), len(pool)))
    chosen += random.sample(DRINKS, random.randint(1, 3))
    items_of_outlet[o] = []
    for (name, cat, lo, hi, veg, recipe) in chosen:
        item_id += 1
        price = money(round(random.uniform(lo, hi) * 4) / 4)
        rows["MenuItem"].append((item_id, o, name, cat, price, veg, random.random() < 0.9))
        items_of_outlet[o].append(item_id)
        item_price[item_id], item_name[item_id] = price, name
        for ing in [x.strip() for x in recipe.split(",")]:
            iid = ING_ID[ing]
            rows["MenuItemIngredient"].append((item_id, iid, serving_qty[(name, iid)]))

# =====================================================================
# CampusEvent
# =====================================================================
rows["CampusEvent"], events_on = [], {}
ev = []
d = START
while d <= END:                                   # home football games on Saturdays
    # the season runs from Sep 12 to the Saturday before Thanksgiving
    if d.weekday() == 5 and date(2026, 9, 12) <= d <= date(2026, 11, 21) and random.random() < 0.8:
        ev.append((25, "Husky Football Home Game", "sports", d, time(12, 0), time(17, 0),
                   random.randint(3000, 6000)))
    d += timedelta(days=1)
ev += [(10, "New Student Orientation", "orientation", date(2026, 9, 2), time(9, 0), time(16, 0), 2500),
       (1, "Fall Club Fair", "club fair", date(2026, 9, 10), time(11, 0), time(15, 0), 1800),
       (4, "Fall Career Fair", "career fair", date(2026, 10, 7), time(10, 0), time(16, 0), 2200),
       (4, "Engineering Career Fair", "career fair", date(2026, 10, 21), time(10, 0), time(16, 0), 1500),
       (21, "International Food Festival", "festival", date(2026, 10, 17), time(11, 0), time(18, 0), 3000),
       (11, "HuskyHacks Hackathon", "hackathon", date(2026, 10, 31), time(9, 0), time(21, 0), 600),
       (11, "HuskyHacks Hackathon", "hackathon", date(2026, 11, 1), time(9, 0), time(18, 0), 500),
       (13, "Fall Concert Series", "concert", date(2026, 9, 25), time(17, 0), time(21, 0), 1200),
       (13, "Fall Concert Series", "concert", date(2026, 10, 23), time(17, 0), time(21, 0), 1400),
       (9, "Halloween Night Market", "festival", date(2026, 10, 30), time(17, 0), time(21, 0), 2000),
       # end of semester (classes end, then finals week)
       (13, "Winter Concert", "concert", date(2026, 12, 3), time(17, 0), time(21, 0), 1500),
       (21, "Winter Lights Festival", "festival", date(2026, 12, 5), time(15, 0), time(20, 0), 2500),
       (4, "Capstone Project Expo", "career fair", date(2026, 12, 8), time(10, 0), time(15, 0), 1200)]
for _ in range(20):                                # guest lectures on weekdays
    dd = rand_date(START, END)
    while dd.weekday() >= 5 or on_break(dd):
        dd = rand_date(START, END)
    ev.append((random.choice([2, 6, 7, 12, 18, 23]), "Distinguished Guest Lecture", "lecture", dd,
               time(12, 0), time(14, 0), random.randint(200, 700)))
ev.sort(key=lambda e: (e[3], e[4]))
for eid, e in enumerate(ev, start=1):
    rows["CampusEvent"].append((eid,) + e)
    events_on.setdefault(e[3], []).append(e)

# =====================================================================
# Schedule (trucks follow events)
# =====================================================================
rows["Schedule"], schedule_info, sid = [], {}, 0
for o in range(1, N_OUTLETS + 1):
    last_day = date(2026, 9, 30) if o in inactive_outlets else END
    for d in days(START, last_day):
        todays = events_on.get(d, [])
        slots = []
        if o in fixed_outlets:
            if d == THANKSGIVING:
                pass                                  # closed on Thanksgiving Day
            elif on_break(d):
                slots.append((fixed_site[o], time(10, 0), time(15, 0)))
            else:
                st, et = (time(8, 0), time(20, 0)) if d.weekday() < 5 else (time(10, 0), time(16, 0))
                slots.append((fixed_site[o], st, et))
        elif d.weekday() < 5:
            if random.random() < (0.15 if on_break(d) else 0.7):
                for st, et in [(time(11, 0), time(14, 30)), (time(17, 0), time(20, 0))]:
                    if (st.hour == 11 and random.random() < 0.75) or (st.hour == 17 and random.random() < 0.35):
                        overlap = [e for e in todays if e[4] < et and e[5] > st]
                        if overlap and random.random() < 0.5:
                            loc = random.choices([e[0] for e in overlap], [e[6] for e in overlap])[0]
                        else:
                            loc = random.choice(truck_locations)
                        slots.append((loc, st, et))
        else:
            if todays and random.random() < 0.45:
                e = random.choice(todays)
                slots.append((e[0], e[4], e[5]))
            elif random.random() < 0.12:
                slots.append((random.choice(truck_locations), time(12, 0), time(17, 0)))
        for loc, st, et in slots:
            sid += 1
            rows["Schedule"].append((sid, o, loc, d, d.strftime("%A"), st, et))
            schedule_info[sid] = (o, loc, d, st, et)

# =====================================================================
# Customer (with cuisine preferences shaped by department)
# =====================================================================
rows["Customer"], customer_dept, customer_reg, prefs = [], {}, {}, {}
dept_taste = {dp: random.sample(range(1, len(CUISINES) + 1), 3) for dp in ACADEMIC_DEPTS + STAFF_DEPTS}
for c in range(1, N_CUSTOMERS + 1):
    fn, ln = random.choice(FIRST), random.choice(LAST)
    ctype = random.choices(["student", "professor", "staff"], [80, 8, 12])[0]
    dept = random.choice(ACADEMIC_DEPTS) if ctype != "staff" else random.choice(STAFF_DEPTS)
    reg = rand_date(date(2023, 8, 1), date(2026, 8, 31))
    rows["Customer"].append((c, f"{fn} {ln}", ctype, f"{fn.lower()}.{ln.lower()}{c}@northeastern.edu",
                             dept, reg))
    customer_dept[c], customer_reg[c] = dept, reg
    prefs[c] = {random.choice(dept_taste[dept]) if random.random() < 0.65
                else random.randint(1, len(CUISINES)) for _ in range(2)}
base_weight = {c: random.paretovariate(2.0) for c in range(1, N_CUSTOMERS + 1)}
cust_picker = {cu: Picker(range(1, N_CUSTOMERS + 1),
                          [base_weight[c] * (4 if cu in prefs[c] else 1) for c in range(1, N_CUSTOMERS + 1)])
               for cu in range(1, len(CUISINES) + 1)}

# =====================================================================
# Promotion
# =====================================================================
rows["Promotion"], promos_of_outlet, used_codes = [], {}, set()
pid = 0
for o in range(1, N_OUTLETS + 1):
    if o in inactive_outlets:
        continue
    for _ in range(random.choice([0, 1, 1, 2])):
        pid += 1
        start = rand_date(date(2026, 9, 7), date(2026, 11, 1))
        end = min(END, start + timedelta(days=random.choice([6, 9, 13, 20])))
        pct = random.choice([10, 10, 15, 15, 20, 25])
        code = f"{brands[outlet_vendor[o]].split()[0].upper()}{pct}{pid:03d}"
        theme = random.choice(["Midterm fuel", "Game day", "Welcome back", "Lunch rush",
                               "Fall flavors", "Study break"])
        rows["Promotion"].append((pid, o, code, f"{theme}: {pct}% off your order", pct, start, end))
        promos_of_outlet.setdefault(o, []).append((pid, pct, start, end))


def active_promo(o, d):
    for p in promos_of_outlet.get(o, []):
        if p[2] <= d <= p[3]:
            return p
    return None


# =====================================================================
# SalesOrder, OrderItem, Payment
# =====================================================================
sched_ids = list(schedule_info)
sched_weight = []
for s in sched_ids:
    o, loc, d, st, et = schedule_info[s]
    hours = (datetime.combine(d, et) - datetime.combine(d, st)).seconds / 3600
    w = outlet_popularity[o] * loc_popularity[loc] * hours
    for e in events_on.get(d, []):
        if e[0] == loc and e[4] < et and e[5] > st:
            w *= 1 + e[6] / 1200                    # events raise demand
    if active_promo(o, d):
        w *= 1.35                                   # promotions raise demand
    if on_break(d):
        w *= 0.5                                    # few people on campus over the break
    sched_weight.append(w)

chosen = random.choices(sched_ids, sched_weight, k=N_ORDERS)
chosen.sort(key=lambda s: (schedule_info[s][2], schedule_info[s][3]))
rows["SalesOrder"], rows["OrderItem"], rows["Payment"] = [], [], []
order_meta = {}
for oid, s in enumerate(chosen, start=1):
    o, loc, d, st, et = schedule_info[s]
    start_dt = datetime.combine(d, st)
    span = int((datetime.combine(d, et) - start_dt).total_seconds()) - 600
    when = start_dt + timedelta(seconds=random.randint(0, span))
    cust = cust_picker[outlet_cuisine[o]].pick()
    pay = random.choices(["card", "mobile", "cash"], [50, 38, 12])[0]
    if d >= END - timedelta(days=1) and random.random() < 0.3:
        status = "placed"
    else:
        status = "cancelled" if random.random() < 0.06 else "completed"
    promo = active_promo(o, d)
    promo_id = promo[0] if promo and random.random() < 0.35 else None
    pct = promo[1] if promo_id else 0

    n_lines = min(len(items_of_outlet[o]), random.choices([1, 2, 3, 4], [40, 35, 18, 7])[0])
    gross, names = Decimal("0"), []
    for line, item in enumerate(random.sample(items_of_outlet[o], n_lines), start=1):
        qty = random.choices([1, 2, 3], [80, 16, 4])[0]
        price = item_price[item]
        if d < date(2026, 10, 15) and random.random() < 0.06:   # sold before a price increase
            price = max(Decimal("0.50"), price - Decimal("0.50"))
        rows["OrderItem"].append((oid, line, item, qty, price))
        gross += qty * price
        names.append(item_name[item])
    total = money(gross * (Decimal(100 - pct) / 100))
    rows["SalesOrder"].append((oid, cust, s, promo_id, when, pay, status, total))
    order_meta[oid] = (cust, o, d, status, names)

    if status == "completed" or (status == "cancelled" and random.random() < 0.5):
        tip = Decimal("0.00")
        if pay != "cash" and status == "completed" and random.random() < 0.45:
            tip = money(total * Decimal(str(random.choice([0.10, 0.15, 0.18, 0.20]))))
        brand = None if pay == "cash" else random.choices(
            ["visa", "mastercard", "amex", "discover"], [45, 30, 15, 10])[0]
        rows["Payment"].append((len(rows["Payment"]) + 1, oid, total, tip, brand, f"TXN{oid:08d}",
                                when + timedelta(minutes=random.randint(1, 5)),
                                "approved" if status == "completed" else "refunded"))

# =====================================================================
# Review (text mentions the ordered dish)
# =====================================================================
rows["Review"] = []
completed = [oid for oid, m in order_meta.items() if m[3] == "completed"]
for rid, oid in enumerate(sorted(random.sample(completed, N_REVIEWS)), start=1):
    cust, o, d, _, names = order_meta[oid]
    rating = int(min(5, max(1, round(random.gauss(outlet_quality[o], 0.9)))))
    tone = "good" if rating >= 4 else ("mid" if rating == 3 else "bad")
    adjectives, extras = REVIEW_TEXT[tone]
    comment = None
    if random.random() < 0.85:
        comment = f"The {random.choice(names).lower()} was {random.choice(adjectives)}. " + \
                  " ".join(random.sample(extras, random.randint(1, 2)))
    rows["Review"].append((rid, cust, o, rating, comment,
                           min(END, d + timedelta(days=random.choice([0, 0, 1, 1, 2, 3, 5, 7])))))

# =====================================================================
# FavoriteOutlet (customers favorite outlets they order from)
# =====================================================================
visits, first_visit = {}, {}
for oid, (cust, o, d, status, _) in order_meta.items():
    visits[(cust, o)] = visits.get((cust, o), 0) + 1
    first_visit[(cust, o)] = min(first_visit.get((cust, o), d), d)
rows["FavoriteOutlet"] = []
for (cust, o), n in sorted(visits.items()):
    if random.random() < (0.6 if n >= 3 else 0.35 if n == 2 else 0.05):
        rows["FavoriteOutlet"].append((cust, o, min(END, first_visit[(cust, o)] +
                                                    timedelta(days=random.randint(0, 10)))))

# =====================================================================
# Friendship (mostly within a department)
# =====================================================================
by_dept = {}
for c, dp in customer_dept.items():
    by_dept.setdefault(dp, []).append(c)
pairs = set()
for c in range(1, N_CUSTOMERS + 1):
    if random.random() < 0.1:
        continue                                    # some customers have no friends on the app
    for _ in range(min(12, int(random.expovariate(1 / 2.5)) + 1)):
        f = random.choice(by_dept[customer_dept[c]]) if random.random() < 0.7 \
            else random.randint(1, N_CUSTOMERS)
        if f != c:
            pairs.add((min(c, f), max(c, f)))
rows["Friendship"] = [(a, b, rand_date(max(customer_reg[a], customer_reg[b]), END))
                      for a, b in sorted(pairs)]

# =====================================================================
# Supplier, Purchase, PurchaseItem
# =====================================================================
rows["Supplier"], suppliers_of_type = [], {}
types = list(SUPPLIER_TYPES)
for s in range(1, 31):
    stype = types[(s - 1) % len(types)]
    name = f"{random.choice(['North', 'Bay', 'Harbor', 'Liberty', 'Charles', 'Summit', 'Prime', 'Coastal'])} " \
           f"{random.choice(['Foods', 'Supply', 'Provisions', 'Distributors', 'Trading', 'Farms'])} {s}"
    rows["Supplier"].append((s, name, stype, random.choice(REGIONS),
                             f"orders{s}@{name.split()[0].lower()}supply.com"))
    suppliers_of_type.setdefault(stype, []).append(s)
type_of_category = {cat: t for t, cats in SUPPLIER_TYPES.items() for cat in cats}

# ingredients each vendor uses, grouped by category
vendor_ings = {v: {} for v in range(1, N_VENDORS + 1)}
outlet_of_item = {r[0]: r[1] for r in rows["MenuItem"]}
for (iid_item, iid, _) in rows["MenuItemIngredient"]:
    v = outlet_vendor[outlet_of_item[iid_item]]
    vendor_ings[v].setdefault(ING_BY_ID[iid][1], set()).add(iid)

vendor_revenue = {v: Decimal("0") for v in range(1, N_VENDORS + 1)}
for (oid, cust, s, promo_id, when, pay, status, total) in rows["SalesOrder"]:
    if status == "completed":
        vendor_revenue[outlet_vendor[schedule_info[s][0]]] += total

rows["Purchase"], rows["PurchaseItem"] = [], []


def add_purchase(v, category, supplier, pdate, budget):
    pid_ = len(rows["Purchase"]) + 1
    ings = sorted(vendor_ings[v][category])
    lines = random.sample(ings, min(len(ings), random.randint(2, 6)))
    weights = [random.uniform(0.5, 1.5) for _ in lines]
    total_cost = Decimal("0")
    for line, (iid, w) in enumerate(zip(lines, weights), start=1):
        unit_cost = money(float(ING_BY_ID[iid][3]) * random.uniform(0.92, 1.08))
        # whole units (kg, liters or pieces), so line_cost needs no rounding
        qty = Decimal(max(1, round(budget * w / sum(weights) / float(unit_cost))))
        rows["PurchaseItem"].append((pid_, line, iid, qty, unit_cost))
        total_cost += qty * unit_cost
    age = (END - pdate).days
    status = "paid" if age > 14 else ("received" if age > 3 else random.choice(["ordered", "received"]))
    rows["Purchase"].append((pid_, v, supplier, pdate, category, total_cost, status))


# Each vendor's total supply cost is set to 45%-110% of its sales:
# - the purchase shares are normalized, so they add up to exactly the budget
# - small budgets are split into fewer purchases (about $150 or more each), so
#   rounding quantities up to whole units cannot push the total over budget
# - a supplier that got no purchase takes over a planned purchase of its type
#   instead of receiving an extra one, so the coverage rule adds no cost
purchase_plan = []
for v in range(1, N_VENDORS + 1):
    retired = v in retired_vendors
    budget = float(vendor_revenue[v]) * random.uniform(0.45, 1.10) or 300.0
    n = random.randint(4, 8) if retired else random.randint(20, 40)
    n = max(2, min(n, int(budget // 150)))
    cats = list(vendor_ings[v])
    cat_w = [len(vendor_ings[v][c]) for c in cats]
    last_day = date(2026, 9, 30) if retired else END
    ws = [random.uniform(0.3, 1.7) for _ in range(n)]
    for w in ws:
        cat = random.choices(cats, cat_w)[0]
        purchase_plan.append([v, cat, rand_date(START, last_day), budget * w / sum(ws),
                              random.choice(suppliers_of_type[type_of_category[cat]])])
purchase_plan.sort(key=lambda p: p[2])
used = {p[4] for p in purchase_plan}
for sup in range(1, 31):                            # every supplier has >= 1 purchase
    if sup in used:
        continue
    stype = rows["Supplier"][sup - 1][2]
    load = {}
    for p in purchase_plan:
        load[p[4]] = load.get(p[4], 0) + 1
    # take a purchase of the same supplier type from a supplier that has others
    swap = [p for p in purchase_plan if type_of_category[p[1]] == stype and load[p[4]] > 1]
    if swap:
        random.choice(swap)[4] = sup
    else:
        cat = SUPPLIER_TYPES[stype][0]
        v = random.choice([v for v in vendor_ings if cat in vendor_ings[v] and v not in retired_vendors])
        purchase_plan.append([v, cat, rand_date(START, END), random.uniform(150, 400), sup])
    used.add(sup)
for v, cat, pdate, budget, sup in purchase_plan:
    add_purchase(v, cat, sup, pdate, budget)

# =====================================================================
# Write the SQL file
# =====================================================================
COLUMNS = {
    "Cuisine": "cuisine_id, name, description",
    "Location": "location_id, name, campus_area, latitude, longitude, zone_type",
    "Ingredient": "ingredient_id, name, category, unit, cost_per_unit, allergen",
    "Vendor": "vendor_id, business_name, owner_name, phone, email, license_no, join_date, status",
    "Customer": "customer_id, name, customer_type, email, department, registration_date",
    "Supplier": "supplier_id, name, supplier_type, region, contact",
    "Outlet": "outlet_id, vendor_id, cuisine_id, name, outlet_type, avg_rating, active_status",
    "FoodTruck": "outlet_id, plate_no, truck_length_ft, max_orders_per_hour",
    "FixedStore": "outlet_id, building_name, unit_no, seating_capacity, square_feet",
    "MenuItem": "item_id, outlet_id, item_name, category, price, is_vegetarian, is_available",
    "MenuItemIngredient": "item_id, ingredient_id, quantity_per_serving",
    "Schedule": "schedule_id, outlet_id, location_id, service_date, day_of_week, start_time, end_time",
    "CampusEvent": "event_id, location_id, name, event_type, event_date, start_time, end_time, expected_attendance",
    "Promotion": "promotion_id, outlet_id, code, description, discount_pct, start_date, end_date",
    "SalesOrder": "order_id, customer_id, schedule_id, promotion_id, order_datetime, payment_method, status, total_amount",
    "OrderItem": "order_id, line_nr, item_id, quantity, unit_price",
    "Payment": "payment_id, order_id, amount, tip_amount, card_brand, transaction_ref, paid_at, payment_status",
    "Review": "review_id, customer_id, outlet_id, rating, comment, review_date",
    "FavoriteOutlet": "customer_id, outlet_id, added_date",
    "Friendship": "customer_id_1, customer_id_2, since_date",
    "Purchase": "purchase_id, vendor_id, supplier_id, purchase_date, category, total_cost, status",
    "PurchaseItem": "purchase_id, line_nr, ingredient_id, quantity, unit_cost",
}
ORDER = list(COLUMNS)              # parents before children

with open(OUT_FILE, "w", encoding="utf-8") as f:
    f.write("-- =====================================================================\n")
    f.write("-- Husky Bites: random data (generated by generate_data.py)\n")
    f.write("-- Run order: 2 (after schema.sql, before views.sql and procedures.sql)\n")
    f.write(f"-- Seed {SEED}; period {START} to {END}\n")
    for t in ORDER:
        f.write(f"--   {t:<20}{len(rows[t]):>7} rows\n")
    f.write(f"--   {'TOTAL':<20}{sum(len(rows[t]) for t in ORDER):>7} rows\n")
    f.write("-- =====================================================================\n\n")
    f.write("USE husky_bites;\nSET NAMES utf8mb4;\nSET SQL_SAFE_UPDATES = 0;\nSTART TRANSACTION;\n\n")
    for table in ORDER:
        data = rows[table]
        f.write(f"-- {table}: {len(data)} rows\n")
        for i in range(0, len(data), 500):
            f.write(f"INSERT INTO {table} ({COLUMNS[table]}) VALUES\n")
            f.write(",\n".join("(" + ", ".join(q(x) for x in r) + ")" for r in data[i:i + 500]))
            f.write(";\n")
        f.write("\n")
    f.write("-- Derived attribute avg_rating (maintained by the application)\n")
    f.write("UPDATE Outlet o\n"
            "LEFT JOIN (SELECT outlet_id, ROUND(AVG(rating), 2) AS r FROM Review GROUP BY outlet_id) t\n"
            "  ON t.outlet_id = o.outlet_id\n"
            "SET o.avg_rating = t.r;\n\n")
    f.write("COMMIT;\nSET SQL_SAFE_UPDATES = 1;\n")

for t in ORDER:
    print(f"{t:<20}{len(rows[t]):>7}")
print(f"{'TOTAL':<20}{sum(len(rows[t]) for t in ORDER):>7}")
