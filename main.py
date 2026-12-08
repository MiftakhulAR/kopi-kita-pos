"""Cafe POS prototype - CLI menu and end-to-end demo.

Run:  python main.py         (interactive menu, saves to cafe.db)
      python main.py demo    (scripted end-to-end scenario for the report, uses a temporary database)

Storage: the CLI, the demo and the web server all load and save through SQLite (db.py).
data.py only supplies the sample rows used to fill an empty database.
"""
import sys
from pathlib import Path

from data import load_sample_data
from db import Database
from functional import haversine_km, sales_report
from models import Order
from rules import RULE_TEXT, build_kb

DISCOUNT_RATE = 0.10
DELIVERY_FEE = 5.00
CAFE_LOCATION = (3.0785, 101.5530)  # cafe pin (Shah Alam)
DB_PATH = Path(__file__).parent / "cafe.db"


def open_store(path=DB_PATH):
    """Open the SQLite store (seed it from data.py when empty) and load the OOP objects."""
    db = Database(path)
    if db.is_empty():
        db.seed(*load_sample_data())
    menu, customers, orders = db.load()
    return db, menu, customers, orders


def records(orders):
    return tuple(o.to_record() for o in orders)


def current_kb(menu, customers, orders, extra=()):
    report = sales_report(records(orders))
    return build_kb(menu, customers, list(orders) + list(extra), report["spend_by_customer"])


def price_order(order, menu, customers, orders):
    """OOP order -> functional report -> logic rules -> OOP pricing actions (nothing paid yet)."""
    kb = current_kb(menu, customers, orders, extra=[order])
    decisions = {"discount": bool(kb.ask(("discount", order.order_id, "?C"))),
                 "free_delivery": bool(kb.ask(("free_delivery", order.order_id)))}
    order.apply_discount(DISCOUNT_RATE if decisions["discount"] else 0.0)
    if order.order_type == "DELIVERY":
        order.set_delivery_fee(0.0 if decisions["free_delivery"] else DELIVERY_FEE)
    return decisions


def checkout(order, menu, customers, orders, payment=None, db=None):
    """Price the order with the rules, take payment, then record it.
    payment: optional callable total -> Payment (default: exact cash).
    db: optional Database; when given, the paid order is saved to SQLite."""
    decisions = price_order(order, menu, customers, orders)
    order.pay(payment(order.total()) if payment else None)
    orders.append(order)
    if db is not None:
        db.save_paid_order(order, menu)
    return decisions


def print_report(orders):
    r = sales_report(records(orders))
    print(f"Paid orders : {r['orders']}")
    print(f"Revenue     : RM{r['revenue']:.2f}")
    print(f"Items sold  : {r['items_sold']}")
    print("Best sellers:", ", ".join(f"{n} ({q})" for n, q in r["best_sellers"]))
    print("Spend/cust  :", r["spend_by_customer"])
    print("Orders > RM50:", ", ".join(f"{o} {c} RM{t:.2f}" for o, c, t in r["big_orders"]) or "none")


def print_rules(menu, customers, orders, open_order_ids=(), delivery_ids=()):
    kb = current_kb(menu, customers, orders)
    print("Rules:")
    for text in RULE_TEXT:
        print("  " + text)
    queries = [("discount", oid, "?C") for oid in open_order_ids] + [
        ("free_drink", "C01"), ("free_drink", "C03"), ("restock", "?I"), ("vip", "?C")] + [
        ("free_delivery", oid) for oid in delivery_ids]
    for q in queries:
        ans = kb.ask(q)
        result = "false." if not ans else ("true." if ans == [{}] else ans)
        print(f"  ?- {q[0]}({', '.join(q[1:])})  =>  {result}")


def demo():
    db, menu, customers, orders = open_store(":memory:")  # same SQLite code path, nothing written to cafe.db

    print("=== [OUTPUT 1] Menu (polymorphic unit_price: Drink vs Food) ===")
    for item in menu.values():
        print(" ", item)
    print("\n=== [OUTPUT 2] Customers ===")
    for c in customers.values():
        print(" ", c)

    print("\n=== [OUTPUT 3] Sales report BEFORE new orders (functional module) ===")
    print_report(orders)

    print("\n=== [OUTPUT 4] New order: member Aisyah (C01) ===")
    o1 = Order(customers["C01"])
    o1.add_item(menu["D04"], 2, "L")
    o1.add_item(menu["F02"], 2)
    o1.add_item(menu["F04"], 1)
    got = checkout(o1, menu, customers, orders, db=db)["discount"]
    print(o1)
    print(f"  rule discount({o1.order_id}, C01) => {got}  -> 10% discount applied" if got else "  no discount")

    print("\n=== [OUTPUT 5] New order: guest Ben (C02) ===")
    o2 = Order(customers["C02"])
    o2.add_item(menu["D01"], 1)
    got = checkout(o2, menu, customers, orders, db=db)["discount"]
    print(o2)
    print(f"  rule discount({o2.order_id}, C02) => {got}  -> normal price")

    print("\n=== [OUTPUT 5b] Delivery orders (free_delivery rule) ===")
    deliveries = []
    for cid, code, place, point in [("C03", "F01", "Seksyen 7, Shah Alam", (3.0680, 101.5420)),   # ~1.7 km
                                    ("C05", "F05", "Jalan Meru, Klang", (3.0500, 101.4950))]:     # ~7.2 km
        d = Order(customers[cid], "DELIVERY")  # order numbers advance on payment, so build one at a time
        d.add_item(menu[code], 2 if code == "F01" else 1)
        d.set_delivery(place, *point, haversine_km(CAFE_LOCATION, point))
        free = checkout(d, menu, customers, orders, db=db)["free_delivery"]
        print(d)
        print(f"  distance {d.delivery['distance_km']} km -> rule free_delivery({d.order_id}) => {free}")
        deliveries.append(d)
    d1, d2 = deliveries

    print("\n=== [OUTPUT 6] Logic queries (rule engine) ===")
    print_rules(menu, customers, orders, open_order_ids=(o1.order_id, o2.order_id),
                delivery_ids=(d1.order_id, d2.order_id))

    print("\n=== [OUTPUT 7] Sales report AFTER new orders ===")
    print_report(orders)
    saved = db.conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    print(f"Orders stored in SQLite: {saved}")


def create_order(db, menu, customers, orders):
    cid = input("Customer ID (e.g. C01): ").strip().upper()
    if cid not in customers:
        print("Unknown customer.")
        return
    order = Order(customers[cid])
    while True:
        code = input("Item code (blank = finish): ").strip().upper()
        if not code:
            break
        if code not in menu:
            print("Unknown item.")
            continue
        try:
            qty = int(input("Qty: "))
            size = input("Size R/L [R]: ").strip().upper() or "R"
            order.add_item(menu[code], qty, size)
        except ValueError as e:
            print("Error:", e)
    if not order.to_record()["lines"]:
        print("Order cancelled (no items).")
        return
    got = checkout(order, menu, customers, orders, db=db)["discount"]
    print(order)
    print("Discount rule fired." if got else "Discount rule not met.")
    print("Saved to cafe.db.")


def interactive():
    db, menu, customers, orders = open_store()
    actions = {
        "1": ("Show menu", lambda: [print(" ", i) for i in menu.values()]),
        "2": ("Show customers", lambda: [print(" ", c) for c in customers.values()]),
        "3": ("Create order", lambda: create_order(db, menu, customers, orders)),
        "4": ("Show orders", lambda: [print(o) for o in orders]),
        "5": ("Sales report (functional)", lambda: print_report(orders)),
        "6": ("Rule checks (logic)", lambda: print_rules(menu, customers, orders)),
    }
    while True:
        print("\n--- CAFE POS ---")
        for key, (label, _) in actions.items():
            print(f" {key}. {label}")
        print(" 0. Exit")
        choice = input("Choose: ").strip()
        if choice == "0":
            break
        if choice in actions:
            actions[choice][1]()
        else:
            print("Invalid choice.")


if __name__ == "__main__":
    demo() if sys.argv[1:] == ["demo"] else interactive()
