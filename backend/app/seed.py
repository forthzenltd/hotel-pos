"""Starter data so the system is usable on day one. Everything here can be edited in the app."""
from sqlalchemy.orm import Session

from .core import hash_password, now
from .models import (Category, DiningTable, InvItem, MenuItem, Recipe, Room, StockMove, Supplier, User)

USERS = [
    ("Owner", "owner", "owner123", "owner"),
    ("Manager", "manager", "manager123", "manager"),
    ("Reception", "reception", "reception123", "reception"),
    ("Waiter", "waiter", "waiter123", "waiter"),
    ("Kitchen", "kitchen", "kitchen123", "kitchen"),
    ("Store keeper", "store", "store123", "store"),
]

# (type, rate before tax)
ROOM_TYPES = {"Single": 1500, "Double": 2500, "Twin": 2500, "Deluxe": 3500, "Family": 4500}
ROOM_PLAN = {  # floor -> list of types for rooms x01..x06
    1: ["Single", "Single", "Double", "Double", "Twin", "Twin"],
    2: ["Double", "Double", "Twin", "Twin", "Deluxe", "Deluxe"],
    3: ["Double", "Deluxe", "Deluxe", "Family", "Family", "Family"],
}

# name, name_ne, category, unit, opening stock, reorder level, cost per unit
STOCK = [
    ("Rice", "चामल", "Food", "kg", 60, 20, 110),
    ("Lentils (Dal)", "दाल", "Food", "kg", 15, 5, 190),
    ("Buff meat", "भैंसीको मासु", "Food", "kg", 12, 5, 480),
    ("Chicken", "कुखुराको मासु", "Food", "kg", 15, 6, 520),
    ("Wheat flour (Maida)", "मैदा", "Food", "kg", 25, 8, 95),
    ("Noodles", "चाउचाउ / नुडल्स", "Food", "kg", 10, 4, 180),
    ("Mixed vegetables", "तरकारी", "Food", "kg", 20, 8, 90),
    ("Potato", "आलु", "Food", "kg", 25, 10, 60),
    ("Eggs", "अण्डा", "Food", "pcs", 120, 40, 22),
    ("Cooking oil", "तेल", "Food", "ltr", 18, 6, 260),
    ("Milk", "दूध", "Food", "ltr", 20, 8, 110),
    ("Sugar", "चिनी", "Food", "kg", 15, 5, 105),
    ("Tea leaves", "चिया पत्ती", "Food", "kg", 3, 1, 600),
    ("Coffee powder", "कफी", "Food", "kg", 2, 0.5, 1800),
    ("Coke 250ml", "कोक", "Drinks", "btl", 48, 24, 48),
    ("Mineral water 1L", "मिनरल वाटर", "Drinks", "btl", 60, 24, 22),
    ("Gorkha beer 650ml", "गोरखा बियर", "Drinks", "btl", 48, 24, 330),
    ("Tuborg beer 650ml", "टुबोर्ग बियर", "Drinks", "btl", 48, 24, 360),
    ("Old Durbar whisky", "ओल्ड दरबार", "Drinks", "ml", 9000, 3000, 1.25),
    ("Bath soap", "साबुन", "Housekeeping", "pcs", 100, 40, 14),
    ("Shampoo sachet", "सम्पु", "Housekeeping", "pcs", 150, 50, 4),
    ("Toilet paper", "टिस्यु पेपर", "Housekeeping", "roll", 60, 24, 25),
    ("Floor cleaner", "फ्लोर क्लिनर", "Housekeeping", "ltr", 10, 3, 180),
    ("LPG cylinder", "ग्यास सिलिन्डर", "Other", "pcs", 4, 2, 1900),
]

# category, name_ne, [(name, name_ne, price, station, [(stock item, qty)])]
MENU = [
    ("Nepali Meals", "नेपाली खाना", [
        ("Veg Dal Bhat Set", "भेज दाल भात सेट", 350, "kitchen", [("Rice", .25), ("Lentils (Dal)", .08), ("Mixed vegetables", .15), ("Cooking oil", .02)]),
        ("Chicken Dal Bhat Set", "चिकेन दाल भात सेट", 550, "kitchen", [("Rice", .25), ("Lentils (Dal)", .08), ("Mixed vegetables", .12), ("Chicken", .15), ("Cooking oil", .03)]),
        ("Buff Sekuwa", "भैंसी सेकुवा", 350, "kitchen", [("Buff meat", .25), ("Cooking oil", .02)]),
        ("Chicken Choila", "चिकेन चोइला", 380, "kitchen", [("Chicken", .25), ("Cooking oil", .02)]),
    ]),
    ("Momo & Noodles", "मःमः र नुडल्स", [
        ("Buff Momo (10 pcs)", "बफ मःमः", 220, "kitchen", [("Buff meat", .15), ("Wheat flour (Maida)", .1), ("Cooking oil", .01)]),
        ("Chicken Momo (10 pcs)", "चिकेन मःमः", 250, "kitchen", [("Chicken", .15), ("Wheat flour (Maida)", .1), ("Cooking oil", .01)]),
        ("Veg Momo (10 pcs)", "भेज मःमः", 180, "kitchen", [("Mixed vegetables", .15), ("Wheat flour (Maida)", .1)]),
        ("Veg Chowmein", "भेज चाउमिन", 200, "kitchen", [("Noodles", .15), ("Mixed vegetables", .1), ("Cooking oil", .02)]),
        ("Chicken Chowmein", "चिकेन चाउमिन", 280, "kitchen", [("Noodles", .15), ("Chicken", .1), ("Cooking oil", .02)]),
        ("Thukpa", "थुक्पा", 260, "kitchen", [("Noodles", .15), ("Mixed vegetables", .1), ("Buff meat", .08)]),
    ]),
    ("Rice & Snacks", "भात र खाजा", [
        ("Chicken Fried Rice", "चिकेन फ्राइड राइस", 300, "kitchen", [("Rice", .2), ("Chicken", .1), ("Eggs", 1), ("Cooking oil", .02)]),
        ("French Fries", "फ्रेन्च फ्राइज", 180, "kitchen", [("Potato", .25), ("Cooking oil", .05)]),
        ("Omelette", "अम्लेट", 120, "kitchen", [("Eggs", 2), ("Cooking oil", .01)]),
    ]),
    ("Tea & Coffee", "चिया र कफी", [
        ("Milk Tea", "दूध चिया", 50, "kitchen", [("Milk", .1), ("Sugar", .01), ("Tea leaves", .003)]),
        ("Black Tea", "कालो चिया", 40, "kitchen", [("Sugar", .01), ("Tea leaves", .003)]),
        ("Coffee", "कफी", 120, "kitchen", [("Milk", .15), ("Sugar", .01), ("Coffee powder", .01)]),
    ]),
    ("Cold Drinks", "चिसो पेय", [
        ("Coke", "कोक", 100, "bar", [("Coke 250ml", 1)]),
        ("Mineral Water 1L", "मिनरल वाटर", 60, "bar", [("Mineral water 1L", 1)]),
    ]),
    ("Beer & Spirits", "बियर र रक्सी", [
        ("Gorkha Beer 650ml", "गोरखा बियर", 600, "bar", [("Gorkha beer 650ml", 1)]),
        ("Tuborg Beer 650ml", "टुबोर्ग बियर", 650, "bar", [("Tuborg beer 650ml", 1)]),
        ("Old Durbar (peg 30ml)", "ओल्ड दरबार पेग", 180, "bar", [("Old Durbar whisky", 30)]),
    ]),
]


def seed(db: Session):
    if db.query(User).count():
        return
    for name, uname, pw, role in USERS:
        db.add(User(name=name, username=uname, password_hash=hash_password(pw), role=role))

    for floor, types in ROOM_PLAN.items():
        for n, typ in enumerate(types, start=1):
            db.add(Room(number=f"{floor}0{n}", type=typ, floor=floor, rate=ROOM_TYPES[typ]))

    for n in range(1, 11):
        db.add(DiningTable(name=f"T{n}", seats=4 if n <= 8 else 6))

    sup = Supplier(name="Kathmandu Fresh Mart (sample)", phone="", address="Kalimati, Kathmandu")
    db.add(sup)
    db.flush()

    inv = {}
    for name, ne, cat, unit, qty, reorder, cost in STOCK:
        it = InvItem(name=name, name_ne=ne, category=cat, unit=unit, stock=qty, reorder_level=reorder, cost=cost)
        db.add(it)
        db.flush()
        db.add(StockMove(item_id=it.id, kind="opening", qty=qty, unit_cost=cost, note="Opening stock", created_at=now()))
        inv[name] = it

    for sort, (cname, cne, items) in enumerate(MENU):
        cat = Category(name=cname, name_ne=cne, sort=sort, station="bar" if all(i[3] == "bar" for i in items) else "kitchen")
        db.add(cat)
        db.flush()
        for name, ne, price, station, recipe in items:
            mi = MenuItem(category_id=cat.id, name=name, name_ne=ne, price=price, station=station)
            db.add(mi)
            db.flush()
            for stock_name, qty in recipe:
                db.add(Recipe(menu_item_id=mi.id, inv_item_id=inv[stock_name].id, qty=qty))
    db.commit()
