"""Cafe POS prototype - CLI menu and end-to-end demo.

Run:  python main.py         (interactive menu)
      python main.py demo    (scripted end-to-end scenario for the report)
"""
import sys

from data import load_sample_data
from functional import sales_report
from models import Order
from rules import RULE_TEXT, build_kb

DISCOUNT_RATE = 0.10
DELIVERY_FEE = 5.00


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


def checkout(order, menu, customers, orders, payment=None):
    """Price the order with the rules, take payment, then record it.
    payment: optional callable total -> Payment (default: exact cash)."""
    decisions = price_order(order, menu, customers, orders)
    order.pay(payment(order.total()) if payment else None)
    orders.append(order)
    return decisions


def print_report(orders):
    r = sales_report(records(orders))
    print(f"Paid orders : {r['orders']}")
    print(f"Revenue     : RM{r['revenue']:.2f}")
    print(f"Items sold  : {r['items_sold']}")
    print("Best sellers:", ", ".join(f"{n} ({q})" for n, q in r["best_sellers"]))
    print("Spend/cust  :", r["spend_by_customer"])
    print("Orders > RM50:", ", ".join(f"{o} {c} RM{t:.2f}" for o, c, t in r["big_orders"]) or "none")


def print_rules(menu, customers, orders, open_order_ids=()):
    kb = current_kb(menu, customers, orders)
    print("Rules:")
    for text in RULE_TEXT:
        print("  " + text)
    queries = [("discount", oid, "?C") for oid in open_order_ids] + [
        ("free_drink", "C01"), ("free_drink", "C03"), ("restock", "?I"), ("vip", "?C")]
    for q in queries:
        ans = kb.ask(q)
        result = "false." if not ans else ("true." if ans == [{}] else ans)
        print(f"  ?- {q[0]}({', '.join(q[1:])})  =>  {result}")


def demo():
    menu, customers, orders = load_sample_data()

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
    got = checkout(o1, menu, customers, orders)["discount"]
    print(o1)
    print(f"  rule discount({o1.order_id}, C01) => {got}  -> 10% discount applied" if got else "  no discount")

    print("\n=== [OUTPUT 5] New order: guest Ben (C02) ===")
    o2 = Order(customers["C02"])
    o2.add_item(menu["D01"], 1)
    got = checkout(o2, menu, customers, orders)["discount"]
    print(o2)
    print(f"  rule discount({o2.order_id}, C02) => {got}  -> normal price")

    print("\n=== [OUTPUT 6] Logic queries (rule engine) ===")
    print_rules(menu, customers, orders, open_order_ids=(o1.order_id, o2.order_id))

    print("\n=== [OUTPUT 7] Sales report AFTER new orders ===")
    print_report(orders)


def create_order(menu, customers, orders):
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
    got = checkout(order, menu, customers, orders)["discount"]
    print(order)
    print("Discount rule fired." if got else "Discount rule not met.")


def interactive():
    menu, customers, orders = load_sample_data()
    actions = {
        "1": ("Show menu", lambda: [print(" ", i) for i in menu.values()]),
        "2": ("Show customers", lambda: [print(" ", c) for c in customers.values()]),
        "3": ("Create order", lambda: create_order(menu, customers, orders)),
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
