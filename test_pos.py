"""Self-check: python test_pos.py (prints OK when every assert passes)."""
from data import load_sample_data
from functional import recursive_sum, sales_report, sales_report_imperative
from main import checkout, price_order, records
from db import Database
from functional import haversine_km
from models import Customer, Order, make_payment
from rules import build_kb

menu, customers, orders = load_sample_data()
recs = records(orders)

# functional and imperative versions agree
f, i = sales_report(recs), sales_report_imperative(recs)
assert f["revenue"] == i["revenue"] and f["items_sold"] == i["items_sold"]
assert recursive_sum((1, 2, 3)) == 6 and recursive_sum(()) == 0

# polymorphism: large drink costs more, food ignores size
assert menu["D01"].unit_price("L") == menu["D01"].unit_price() + 1.50
assert menu["F01"].unit_price("L") == menu["F01"].unit_price()

# filter: orders above RM50 (higher-order filter + map)
from functional import orders_above
assert orders_above(50)(recs) == tuple((r["order_id"], r["customer_id"], r["total"]) for r in recs if r["total"] > 50)
assert orders_above(5)(recs) and orders_above(1000)(recs) == ()

# boundaries: member exactly RM50 -> no discount (rule is T > 50); delivery exactly 3 km -> fee (rule is D < 3)
ob = Order(customers["C01"]); ob.add_item(menu["D01"], 6); ob.add_item(menu["F01"])  # 6*7 + 8 = 50.00
assert ob.subtotal() == 50 and not price_order(ob, menu, customers, orders)["discount"] and ob.total() == 50
od = Order(customers["C02"], "DELIVERY"); od.add_item(menu["F03"]); od.set_delivery("edge", 0, 0, 3.0)
assert not price_order(od, menu, customers, orders)["free_delivery"] and od.total() == 11.00

# member order over RM50 gets discount, guest does not
o1 = Order(customers["C01"]); o1.add_item(menu["D04"], 2, "L"); o1.add_item(menu["F02"], 2); o1.add_item(menu["F04"])
assert checkout(o1, menu, customers, orders)["discount"] and o1.total() == 49.50
o2 = Order(customers["C02"]); o2.add_item(menu["D01"])
assert not checkout(o2, menu, customers, orders)["discount"] and o2.total() == 7.00

# rules: success and failure cases
kb = build_kb(menu, customers, orders, sales_report(records(orders))["spend_by_customer"])
assert kb.ask(("free_drink", "C01")) == [{}]
assert kb.ask(("free_drink", "C03")) == []
assert {a["?I"] for a in kb.ask(("restock", "?I"))} == {"D04", "F02", "F06"}
assert {a["?C"] for a in kb.ask(("member", "?C"))} == {"C01", "C03", "C04"}  # plain facts answer too
assert kb.ask(("member", "C02")) == []

# stock cannot go negative
try:
    Order(customers["C02"]).add_item(menu["F06"], 99)
    raise AssertionError("expected ValueError")
except ValueError:
    pass

# delivery: within 3 km -> free (any subtotal); far -> RM5 fee; QR payment gets a reference
o_small = Order(customers["C02"], "DELIVERY"); o_small.add_item(menu["F03"]); o_small.set_delivery("near", 0, 0, 1.6)
assert price_order(o_small, menu, customers, orders)["free_delivery"] and o_small.total() == 6.00
o3 = Order(customers["C04"], "DELIVERY"); o3.add_item(menu["F05"], 4); o3.set_delivery("near", 0, 0, 2.0)
assert checkout(o3, menu, customers, orders, lambda t: make_payment("QR", t))["free_delivery"]
assert o3.total() == 34.00 and o3.payment.reference.startswith("QR-")
o4 = Order(customers["C02"], "DELIVERY"); o4.add_item(menu["F05"], 4); o4.set_delivery("far", 0, 0, 7.5)
assert not checkout(o4, menu, customers, orders)["free_delivery"] and o4.total() == 39.00

# not enough cash: nothing changes (stock, status, order id counter)
stock_before = menu["F01"].stock
o5 = Order(customers["C02"]); o5.add_item(menu["F01"], 1)
try:
    checkout(o5, menu, customers, orders, lambda t: make_payment("CASH", t, tendered=1))
    raise AssertionError("expected ValueError")
except ValueError:
    pass
assert o5 not in orders and menu["F01"].stock == stock_before and o5.status == "OPEN" and Order(customers["C02"]).order_id == o5.order_id

# cash change
p = make_payment("CASH", 12.5, tendered=20); p.process()
assert p.change() == 7.5
assert round(haversine_km((3.0, 101.5), (3.0, 101.6)), 1) == 11.1

# database round trip
db = Database(":memory:"); db.seed(menu, customers, orders)
m2, c2, o2s = db.load()
assert len(o2s) == len(orders) and m2["F05"].stock == menu["F05"].stock and c2["C04"].points == customers["C04"].points
assert sales_report(records(o2s))["revenue"] == sales_report(records(orders))["revenue"]
new = Customer("C99", "New Person", True)  # first order of a brand-new customer
o6 = Order(new); o6.add_item(m2["F03"]); o6.pay(); db.save_paid_order(o6, m2)
assert db.load()[1]["C99"].points == 6 and db.load()[0]["F03"].stock == m2["F03"].stock

# menu CRUD: setters validate, database keeps the change, sold items cannot be deleted
from models import Drink
for bad in (lambda: m2["D01"].set_price(0), lambda: m2["D01"].set_stock(-1), lambda: m2["D01"].rename("  ")):
    try:
        bad(); raise AssertionError("expected ValueError")
    except ValueError:
        pass
nd = Drink("D07", "Kopi O", 3.5, 10); db.save_menu_item(nd)
assert db.load()[0]["D07"].unit_price("L") == 5.0  # new item is still polymorphic
db.update_menu_item("D07", "Kopi O Ais", 4.0, 25)
r = db.load()[0]["D07"]; assert (r.name, r.base_price, r.stock) == ("Kopi O Ais", 4.0, 25)
assert not db.has_sales("D07") and db.has_sales("F03")
db.delete_menu_item("D07"); assert "D07" not in db.load()[0]
kb2 = build_kb({**m2, "D07": Drink("D07", "Kopi O", 3.5, 2)}, c2, o2s, {})
assert "D07" in {a["?I"] for a in kb2.ask(("restock", "?I"))}  # rules pick up new items automatically

print("OK - all checks passed")
