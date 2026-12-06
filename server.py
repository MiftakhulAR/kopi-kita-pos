"""Web interface for the Cafe POS prototype (Python standard library only).

Run:  python server.py           then open http://127.0.0.1:8000
      python server.py --reset   start again from the sample data
      python server.py --share   also open an ngrok tunnel and print a public link for the group
Data is stored in cafe.db (SQLite) next to this file.
"""
import json
import os
import re
import sqlite3
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from data import load_sample_data
from db import Database
from functional import haversine_km, sales_report
from main import DELIVERY_FEE, DISCOUNT_RATE, current_kb, price_order, records
from models import ORDER_TYPES, Customer, Drink, Food, Order, make_payment
from rules import RULE_GUIDE, RULE_TEXT

PORT = int(os.environ.get("PORT", 8000))  # Render sets PORT; locally it stays 8000
HOST = "0.0.0.0" if "PORT" in os.environ else "127.0.0.1"  # open to the internet only on the host
HERE = Path(__file__).parent
INDEX = HERE / "static" / "index.html"
DB_PATH = HERE / "cafe.db"
CAFE_LOCATION = (3.0785, 101.5530)  # cafe pin on the map (Shah Alam)
MAX_DELIVERY_KM = 10
LOCK = threading.Lock()  # one request at a time touches the shared objects and the DB

if "--reset" in sys.argv and DB_PATH.exists():
    DB_PATH.unlink()
db = Database(DB_PATH)
if db.is_empty():
    db.seed(*load_sample_data())
menu, customers, orders = db.load()


def order_json(o):
    rec, p = o.to_record(), o.payment
    return {
        "order_id": rec["order_id"], "customer": o.customer.name, "customer_id": rec["customer_id"],
        "phone": o.customer.phone,
        "order_type": rec["order_type"], "address": (o.delivery or {}).get("address"),
        "distance_km": rec["distance_km"],
        "lines": [{"name": l.name, "size": l.size, "qty": l.qty,
                   "unit_price": l.unit_price, "amount": round(l.amount, 2)} for l in rec["lines"]],
        "subtotal": rec["subtotal"], "discount": rec["discount"], "delivery_fee": rec["delivery_fee"],
        "total": rec["total"], "status": rec["status"],
        "payment": {"method": p.method(), "paid": p.paid(), "change": p.change(), "reference": p.reference} if p else None,
    }


def answers(kb, goal, var):
    return [a[var] for a in kb.ask(goal)]


def state():
    kb = current_kb(menu, customers, orders)
    return {
        "menu": [{"code": i.code, "name": i.name, "category": i.category(), "price": i.unit_price(),
                  "large_price": i.unit_price("L"), "stock": i.stock} for i in menu.values()],
        "customers": [{"cid": c.cid, "name": c.name, "is_member": c.is_member, "points": c.points, "phone": c.phone}
                      for c in customers.values()],
        "orders": [order_json(o) for o in reversed(orders)],
        "report": sales_report(records(orders)),
        "rules": RULE_TEXT,
        "rule_guide": RULE_GUIDE,
        "sold_codes": sorted({l.code for o in orders for l in o.to_record()["lines"]}),
        "alerts": {"restock": answers(kb, ("restock", "?I"), "?I"),
                   "free_drink": answers(kb, ("free_drink", "?C"), "?C"),
                   "vip": answers(kb, ("vip", "?C"), "?C")},
        "config": {"cafe": CAFE_LOCATION, "max_km": MAX_DELIVERY_KM,
                   "delivery_fee": DELIVERY_FEE, "discount_rate": DISCOUNT_RATE},
    }


PHONE = re.compile(r"^\+?[0-9][0-9 -]{7,16}[0-9]$")


def parse_phone(body):
    phone = str(body.get("phone", "")).strip()
    if phone and not PHONE.match(phone):
        raise ValueError("Phone number must be 9-18 digits (spaces, - and leading + allowed), e.g. 012-345 6789.")
    return phone


def find_customer(name):
    return next((c for c in customers.values() if c.name.casefold() == name.casefold()), None)


def build_order(body):
    """Validate the request and build an unpaid Order. Nothing is changed yet."""
    name = str(body.get("customer_name", "")).strip() or "Walk-in"
    if len(name) > 30:
        raise ValueError("Please enter the customer name (max 30 characters).")
    phone = parse_phone(body)
    customer = find_customer(name)
    new_customer = customer is None
    if new_customer:  # not saved until the order is paid
        customer = Customer(f"C{len(customers) + 1:02d}", name, bool(body.get("is_member")), phone=phone)

    order_type = body.get("order_type", "DINE_IN")
    if order_type not in ORDER_TYPES:
        raise ValueError("Unknown order type.")
    order = Order(customer, order_type)

    items = body.get("items") or []
    if not isinstance(items, list) or not items:
        raise ValueError("Cart is empty.")
    for it in items:
        code, qty, size = it.get("code"), it.get("qty"), it.get("size", "R")
        if code not in menu:
            raise ValueError(f"Unknown item {code}.")
        if not isinstance(qty, int) or isinstance(qty, bool) or qty <= 0:
            raise ValueError("Quantity must be a whole number greater than 0.")
        order.add_item(menu[code], qty, size)  # checks stock and size

    if order_type == "DELIVERY":
        d = body.get("delivery") or {}
        address = str(d.get("address", "")).strip()
        try:
            lat, lng = float(d["lat"]), float(d["lng"])
        except (KeyError, TypeError, ValueError):
            raise ValueError("Click the map to set the delivery location.")
        if not (-90 <= lat <= 90 and -180 <= lng <= 180):
            raise ValueError("Invalid map location.")
        if not (phone or customer.phone):
            raise ValueError("Please enter a phone number for delivery.")
        if not address or len(address) > 200:
            raise ValueError("Please enter the delivery address (max 200 characters).")
        km = haversine_km(CAFE_LOCATION, (lat, lng))
        if km > MAX_DELIVERY_KM:
            raise ValueError(f"Too far for delivery: {km:.1f} km (max {MAX_DELIVERY_KM} km).")
        order.set_delivery(address, lat, lng, km)
    return order, new_customer, phone


def quote(body):
    order, new_customer, phone = build_order(body)
    extra = {} if not new_customer else {order.customer.cid: order.customer}
    decisions = price_order(order, menu, {**customers, **extra}, orders)
    return {"customer": {"name": order.customer.name, "cid": order.customer.cid, "new": new_customer,
                         "is_member": order.customer.is_member, "points": order.customer.points,
                         "phone": phone or order.customer.phone},
            "decisions": decisions, "subtotal": order.subtotal(), "discount": order.to_record()["discount"],
            "delivery_fee": order.to_record()["delivery_fee"], "distance_km": order.to_record()["distance_km"],
            "total": order.total(), "order_id": order.order_id}


def place_order(body):
    order, new_customer, phone = build_order(body)
    all_customers = {**customers, order.customer.cid: order.customer}
    decisions = price_order(order, menu, all_customers, orders)
    p = body.get("payment") or {}
    tendered = p.get("tendered")
    if p.get("method") == "CASH":
        if isinstance(tendered, bool) or not isinstance(tendered, (int, float)):
            raise ValueError("Enter the cash received.")
    order.pay(make_payment(p.get("method"), order.total(), tendered))  # raises before any change if it fails
    if phone:  # new or updated number is stored only once the payment succeeded
        order.customer.set_phone(phone)
    if new_customer:
        customers[order.customer.cid] = order.customer
    orders.append(order)
    db.save_paid_order(order, menu)
    return {"order": order_json(order), "decisions": decisions, "new_customer": new_customer}


def add_customer(body):
    name = str(body.get("name", "")).strip()
    if not name or len(name) > 30:
        raise ValueError("Name is required (max 30 characters).")
    if find_customer(name):
        raise ValueError(f"Customer '{name}' already exists.")
    c = Customer(f"C{len(customers) + 1:02d}", name, bool(body.get("is_member")), phone=parse_phone(body))
    db.save_customer(c)
    customers[c.cid] = c
    return {"cid": c.cid}


# ---------- menu & stock CRUD (cashier page) ----------
def parse_price(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 < v <= 999.99:
        raise ValueError("Price must be a number between RM0.01 and RM999.99.")
    return round(float(v), 2)


def parse_qty(v, label, low=0):
    if isinstance(v, bool) or not isinstance(v, int) or not low <= v <= 9999:
        raise ValueError(f"{label} must be a whole number from {low} to 9999.")
    return v


def parse_item_name(v, code=None):
    name = str(v or "").strip()
    if not name or len(name) > 30:
        raise ValueError("Item name is required (max 30 characters).")
    if any(i.name.casefold() == name.casefold() and i.code != code for i in menu.values()):
        raise ValueError(f"'{name}' is already on the menu.")
    return name


def menu_item(body):
    code = body.get("code")
    if code not in menu:
        raise ValueError("Unknown menu item (it may have been deleted). Refresh the page.")
    return menu[code]


def menu_add(body):
    """Create: the class (Food or Drink) decides how the new item is priced."""
    cls = {"Drink": Drink, "Food": Food}.get(body.get("category"))
    if cls is None:
        raise ValueError("Choose a category: Drink or Food.")
    name = parse_item_name(body.get("name"))
    price, stock = parse_price(body.get("price")), parse_qty(body.get("stock", 0), "Stock")
    prefix = "D" if cls is Drink else "F"
    used = [int(c[1:]) for c in menu if c.startswith(prefix)]
    code = f"{prefix}{max(used, default=0) + 1:02d}"
    if len(code) > 3:
        raise ValueError(f"The {cls.__name__} menu is full (99 items).")
    item = cls(code, name, price, stock)
    db.save_menu_item(item)  # database first, then memory
    menu[code] = item
    return {"code": code}


def menu_update(body):
    """Update: name, price and stock, or add received stock (add_stock)."""
    item = menu_item(body)
    name = parse_item_name(body.get("name", item.name), item.code)
    price = parse_price(body.get("price", item.base_price))
    stock = parse_qty(body.get("stock", item.stock), "Stock")
    if "add_stock" in body:
        stock = item.stock + parse_qty(body["add_stock"], "Stock received", low=1)
        if stock > 9999:
            raise ValueError("Stock cannot go above 9999.")
    db.update_menu_item(item.code, name, price, stock)
    item.rename(name); item.set_price(price); item.set_stock(stock)
    return {"code": item.code, "stock": stock}


def menu_delete(body):
    """Delete: only items never sold, so old receipts and reports stay correct."""
    item = menu_item(body)
    if db.has_sales(item.code):
        raise ValueError(f"{item.name} has sales history, so it can't be deleted. "
                         "Set its stock to 0 to stop selling it.")
    db.delete_menu_item(item.code)
    del menu[item.code]
    return {"deleted": item.code}


GOAL = re.compile(r"^\s*([a-z_]+)\s*\(([^()]*)\)\s*\.?\s*$")


def run_query(body):
    m = GOAL.match(str(body.get("goal", "")))
    if not m:
        raise ValueError("Query format: name(arg1, arg2). Variables start with ?, e.g. restock(?I)")
    def arg(a):  # "4" -> 4, "2.5" -> 2.5, so numbers match numeric facts
        try:
            return int(a)
        except ValueError:
            try:
                return float(a)
            except ValueError:
                return a
    goal = (m.group(1), *[arg(a.strip()) for a in m.group(2).split(",") if a.strip()])
    found = current_kb(menu, customers, orders).ask(goal)
    return {"goal": goal, "result": bool(found), "answers": found}


ROUTES = {"/api/quote": quote, "/api/order": place_order, "/api/customer": add_customer, "/api/query": run_query,
          "/api/menu/add": menu_add, "/api/menu/update": menu_update, "/api/menu/delete": menu_delete}


MENU_IMG = re.compile(r"^/img/menu/([DF]\d\d\.jpg)$")  # only menu photos, no other paths


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, payload, ctype="application/json"):
        data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self._send(200, INDEX.read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/api/state":
            with LOCK:
                self._send(200, state())
        elif (m := MENU_IMG.match(self.path)) and (HERE / "static" / "img" / "menu" / m[1]).is_file():
            self._send(200, (HERE / "static" / "img" / "menu" / m[1]).read_bytes(), "image/jpeg")
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        handler = ROUTES.get(self.path)
        if handler is None:
            return self._send(404, {"error": "not found"})
        try:
            length = int(self.headers.get("Content-Length", 0))
            if length > 100_000:
                raise ValueError("Request too large.")
            body = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(body, dict):
                raise ValueError("Body must be a JSON object.")
            with LOCK:
                self._send(200, handler(body))
        except (ValueError, TypeError, AttributeError) as e:  # JSONDecodeError is a ValueError
            self._send(400, {"error": str(e)})
        except sqlite3.Error as e:
            print("DATABASE ERROR:", e)
            self._send(500, {"error": f"Database error: {e}. Restart the server to reload saved data."})

    def log_message(self, fmt, *args):
        print(f"[{self.log_date_time_string()}] {fmt % args}")


def share():
    """--share: open an ngrok tunnel and print its public link (needs ngrok with an authtoken)."""
    import subprocess
    try:
        tunnel = subprocess.Popen(["ngrok", "http", str(PORT), "--log", "stdout", "--log-format", "json"],
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    except FileNotFoundError:
        print("ngrok not found. Install it, then run: ngrok config add-authtoken <your-token>")
        return None

    def watch():
        failed = False
        for line in tunnel.stdout:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if entry.get("msg") == "started tunnel":
                print(f"\n  Public link for the group: {entry['url']}\n")
            elif entry.get("lvl") in ("eror", "crit") and not failed:  # ngrok repeats the same error; show it once
                failed = True
                err = str(entry.get("err") or entry.get("msg"))
                print("ngrok error: " + ("this link is already open in another terminal or ngrok window. "
                                         "Close that one, then run this again." if "ERR_NGROK_334" in err
                                         else err.splitlines()[0]))
        print("ngrok stopped - the public link does not work. The cafe still runs on this laptop only.")

    threading.Thread(target=watch, daemon=True).start()
    return tunnel


if __name__ == "__main__":
    ThreadingHTTPServer.allow_reuse_address = sys.platform != "win32"  # on Windows it lets a 2nd server share the port
    try:
        server = ThreadingHTTPServer((HOST, PORT), Handler)  # bind first, so a busy port fails before ngrok starts
    except OSError:
        sys.exit(f"Port {PORT} is busy: the cafe is probably already running in another terminal. Stop it first (Ctrl+C).")
    print(f"Cafe POS running at http://{HOST}:{PORT}  (Ctrl+C to stop)  - data: {DB_PATH.name}")
    tunnel = share() if "--share" in sys.argv else None
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if tunnel:
            tunnel.terminate()
