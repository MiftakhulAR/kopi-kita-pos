"""SQLite persistence: the one data-storage method of the prototype.

OOP objects stay the working model in memory; this module loads them at start-up
and writes every change (new customer, paid order, stock, points) back to cafe.db.
"""
import sqlite3

from models import (CashPayment, Customer, Drink, EWalletPayment, Food, Order, OrderLine,
                    QRPayment)

SCHEMA = """
CREATE TABLE IF NOT EXISTS menu_items (
    code TEXT PRIMARY KEY, name TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('Food', 'Drink')),
    base_price REAL NOT NULL, stock INTEGER NOT NULL CHECK (stock >= 0));
CREATE TABLE IF NOT EXISTS customers (
    cid TEXT PRIMARY KEY, name TEXT NOT NULL,
    is_member INTEGER NOT NULL, points INTEGER NOT NULL, phone TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(cid),
    order_type TEXT NOT NULL, discount REAL NOT NULL, delivery_fee REAL NOT NULL,
    address TEXT, lat REAL, lng REAL, distance_km REAL,
    total REAL NOT NULL, payment_method TEXT NOT NULL, amount_paid REAL NOT NULL,
    payment_ref TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS order_lines (
    order_id TEXT NOT NULL REFERENCES orders(order_id), line_no INTEGER NOT NULL,
    code TEXT NOT NULL, name TEXT NOT NULL, category TEXT NOT NULL, size TEXT NOT NULL,
    qty INTEGER NOT NULL, unit_price REAL NOT NULL, PRIMARY KEY (order_id, line_no));
"""
PAYMENTS = {"CASH": CashPayment, "QR": QRPayment, "EWALLET": EWalletPayment}


class Database:
    def __init__(self, path):
        self.conn = sqlite3.connect(path, check_same_thread=False)  # server serialises access with a lock
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA)
        cols = {r["name"] for r in self.conn.execute("PRAGMA table_info(customers)")}
        if "phone" not in cols:  # upgrade a cafe.db created before phone numbers existed
            self.conn.execute("ALTER TABLE customers ADD COLUMN phone TEXT NOT NULL DEFAULT ''")
            self.conn.commit()
        with self.conn:  # card payment was replaced by QR; keep old cafe.db files loadable
            self.conn.execute("UPDATE orders SET payment_method = 'QR' WHERE payment_method = 'CARD'")

    def is_empty(self):
        return self.conn.execute("SELECT COUNT(*) FROM menu_items").fetchone()[0] == 0

    def seed(self, menu, customers, orders):
        with self.conn:
            self.conn.executemany("INSERT INTO menu_items VALUES (?, ?, ?, ?, ?)",
                                  [(i.code, i.name, i.category(), i.base_price, i.stock) for i in menu.values()])
            for c in customers.values():
                self.save_customer(c, commit=False)
            for o in orders:
                self._insert_order(o)

    def save_customer(self, c, commit=True):
        sql = ("INSERT INTO customers (cid, name, is_member, points, phone) VALUES (?, ?, ?, ?, ?) "
               "ON CONFLICT(cid) DO UPDATE SET name = excluded.name, points = excluded.points, phone = excluded.phone")
        args = (c.cid, c.name, int(c.is_member), c.points, c.phone)
        if commit:
            with self.conn:
                self.conn.execute(sql, args)
        else:
            self.conn.execute(sql, args)

    # menu CRUD (used by the cashier's Menu & Stock page)
    def save_menu_item(self, i):
        with self.conn:
            self.conn.execute(
                "INSERT INTO menu_items VALUES (?, ?, ?, ?, ?) ON CONFLICT(code) DO UPDATE SET "
                "name = excluded.name, base_price = excluded.base_price, stock = excluded.stock",
                (i.code, i.name, i.category(), i.base_price, i.stock))

    def update_menu_item(self, code, name, price, stock):
        with self.conn:
            self.conn.execute("UPDATE menu_items SET name = ?, base_price = ?, stock = ? WHERE code = ?",
                              (name, price, stock, code))

    def has_sales(self, code):
        return self.conn.execute("SELECT 1 FROM order_lines WHERE code = ? LIMIT 1", (code,)).fetchone() is not None

    def delete_menu_item(self, code):
        with self.conn:
            self.conn.execute("DELETE FROM menu_items WHERE code = ?", (code,))

    def _insert_order(self, o):
        d, p = o.delivery or {}, o.payment
        self.conn.execute(
            "INSERT INTO orders (order_id, customer_id, order_type, discount, delivery_fee, address, lat, lng,"
            " distance_km, total, payment_method, amount_paid, payment_ref) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (o.order_id, o.customer.cid, o.order_type, o.to_record()["discount"], o.to_record()["delivery_fee"],
             d.get("address"), d.get("lat"), d.get("lng"), d.get("distance_km"),
             o.total(), p.method(), p.paid(), p.reference))
        self.conn.executemany(
            "INSERT INTO order_lines VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [(o.order_id, n, l.code, l.name, l.category, l.size, l.qty, l.unit_price)
             for n, l in enumerate(o.to_record()["lines"], 1)])

    def save_paid_order(self, order, menu):
        """One transaction: order + lines + new stock levels + customer points."""
        with self.conn:
            self.save_customer(order.customer, commit=False)  # first: a new customer must exist (foreign key)
            self._insert_order(order)
            codes = {l.code for l in order.to_record()["lines"]}
            self.conn.executemany("UPDATE menu_items SET stock = ? WHERE code = ?",
                                  [(menu[c].stock, c) for c in codes])

    def load(self):
        menu = {}
        for r in self.conn.execute("SELECT * FROM menu_items ORDER BY code"):
            cls = Drink if r["category"] == "Drink" else Food
            menu[r["code"]] = cls(r["code"], r["name"], r["base_price"], r["stock"])
        customers = {r["cid"]: Customer(r["cid"], r["name"], bool(r["is_member"]), r["points"], r["phone"])
                     for r in self.conn.execute("SELECT * FROM customers ORDER BY cid")}
        orders = []
        for r in self.conn.execute("SELECT * FROM orders ORDER BY order_id"):
            lines = [OrderLine(l["code"], l["name"], l["category"], l["size"], l["qty"], l["unit_price"])
                     for l in self.conn.execute(
                         "SELECT * FROM order_lines WHERE order_id = ? ORDER BY line_no", (r["order_id"],))]
            method = r["payment_method"]
            payment = (CashPayment(r["total"], r["amount_paid"], r["payment_ref"]) if method == "CASH"
                       else PAYMENTS[method](r["total"], r["payment_ref"]))
            delivery = ({"address": r["address"], "lat": r["lat"], "lng": r["lng"], "distance_km": r["distance_km"]}
                        if r["order_type"] == "DELIVERY" else None)
            orders.append(Order.restore(r["order_id"], customers[r["customer_id"]], r["order_type"], lines,
                                        r["discount"], delivery, r["delivery_fee"], payment))
        return menu, customers, orders
