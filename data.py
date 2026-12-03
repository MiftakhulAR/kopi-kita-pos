"""Sample data kept in memory: 12 menu items, 5 customers, 8 past orders."""
from models import Customer, Drink, Food, Order


def load_sample_data():
    menu = {i.code: i for i in [
        Drink("D01", "Americano", 7.00, 50),
        Drink("D02", "Cafe Latte", 9.50, 40),
        Drink("D03", "Cappuccino", 9.50, 40),
        Drink("D04", "Matcha Latte", 11.00, 4),
        Drink("D05", "Teh Tarik", 4.50, 60),
        Drink("D06", "Iced Chocolate", 8.50, 30),
        Food("F01", "Nasi Lemak", 8.00, 25),
        Food("F02", "Chicken Sandwich", 10.50, 3),
        Food("F03", "Butter Croissant", 6.00, 20),
        Food("F04", "Chocolate Cake", 9.00, 12),
        Food("F05", "Mee Goreng", 8.50, 18),
        Food("F06", "Banana Bread", 5.00, 2),
    ]}
    customers = {c.cid: c for c in [
        Customer("C01", "Aisyah", True, 60, "012-345 6701"),
        Customer("C02", "Ben", phone="013-222 4410"),
        Customer("C03", "Chong", True, 10, "016-778 2093"),
        Customer("C04", "Devi", True, 30, "019-404 1188"),
        Customer("C05", "Walk-in"),
    ]}
    history = [  # (customer, [(item code, qty, size)])
        ("C01", [("D02", 2, "L"), ("F04", 2, "R")]),
        ("C02", [("D01", 1, "R"), ("F03", 1, "R")]),
        ("C03", [("D05", 2, "R"), ("F01", 2, "R")]),
        ("C04", [("D06", 1, "L"), ("F05", 1, "R")]),
        ("C05", [("D01", 2, "R"), ("F03", 1, "R")]),
        ("C01", [("D03", 1, "R"), ("F01", 1, "R")]),
        ("C02", [("D02", 1, "R"), ("F04", 1, "R")]),
        ("C04", [("D05", 3, "R"), ("F05", 2, "R"), ("F04", 2, "R"), ("D03", 1, "R")]),  # RM58: shows up in "orders above RM50"
    ]
    orders = []
    for cid, items in history:
        order = Order(customers[cid])
        for code, qty, size in items:
            order.add_item(menu[code], qty, size)
        order.pay()
        orders.append(order)
    return menu, customers, orders
