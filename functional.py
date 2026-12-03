"""Q2 - Functional module: daily sales report built from pure functions.

Input : tuple of order records (dicts from Order.to_record()).
Output: dict with orders count, revenue, items sold, best sellers, spend per customer.
Techniques: lambda, map, filter, reduce, recursion, pattern matching, function composition.
"""
from functools import reduce

# small pure building blocks
is_paid = lambda rec: rec["status"] == "PAID"
order_total = lambda rec: rec["total"]
line_qty = lambda line: line.qty


def compose(*fns):
    """compose(f, g, h)(x) == h(g(f(x))) - a left-to-right pipeline."""
    return reduce(lambda f, g: lambda x: g(f(x)), fns, lambda x: x)


def recursive_sum(values):
    """Recursion + pattern matching instead of a loop."""
    match values:
        case []:
            return 0
        case [head, *tail]:
            return head + recursive_sum(tail)


def paid_orders(records):
    return tuple(filter(is_paid, records))


def all_lines(records):
    return reduce(lambda acc, rec: acc + rec["lines"], records, ())


def qty_by_item(lines):
    # each step builds a NEW dict: the accumulator is never mutated
    return reduce(lambda acc, l: {**acc, l.name: acc.get(l.name, 0) + l.qty}, lines, {})


def spend_by_customer(records):
    return reduce(lambda acc, r: {**acc, r["customer_id"]: round(acc.get(r["customer_id"], 0) + r["total"], 2)},
                  records, {})


def top_three(qty_map):
    return tuple(sorted(qty_map.items(), key=lambda kv: (-kv[1], kv[0]))[:3])


best_sellers = compose(paid_orders, all_lines, qty_by_item, top_three)


def revenue_by(field):
    """Higher-order function: returns a NEW function that groups revenue by field."""
    return lambda records: reduce(
        lambda acc, r: {**acc, r[field]: round(acc.get(r[field], 0) + r["total"], 2)}, records, {})


def orders_above(limit):
    """Higher-order filter: orders_above(50)(records) -> paid orders whose total is over limit."""
    return lambda records: tuple(
        map(lambda r: (r["order_id"], r["customer_id"], r["total"]),
            filter(lambda r: r["total"] > limit, paid_orders(records))))


BIG_ORDER = 50  # "filter pesanan di atas RM50"


def haversine_km(a, b):
    """Pure function: great-circle distance between two (lat, lng) points in km."""
    from math import asin, cos, radians, sin, sqrt
    lat1, lng1, lat2, lng2 = map(radians, (*a, *b))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lng2 - lng1) / 2) ** 2
    return 2 * 6371 * asin(sqrt(h))


def sales_report(records):
    paid = paid_orders(records)
    return {
        "orders": len(paid),
        "revenue": round(recursive_sum(tuple(map(order_total, paid))), 2),
        "items_sold": recursive_sum(tuple(map(line_qty, all_lines(paid)))),
        "best_sellers": best_sellers(records),
        "spend_by_customer": spend_by_customer(paid),
        "by_payment": revenue_by("payment_method")(paid),
        "by_type": revenue_by("order_type")(paid),
        "big_orders": orders_above(BIG_ORDER)(paid),
    }


def sales_report_imperative(records):
    """Same result written imperatively, for the Q2(c) comparison."""
    revenue, items, counts = 0.0, 0, {}
    for rec in records:
        if rec["status"] != "PAID":
            continue
        revenue += rec["total"]          # mutable running state
        for line in rec["lines"]:
            items += line.qty
            counts[line.name] = counts.get(line.name, 0) + line.qty
    return {"revenue": round(revenue, 2), "items_sold": items, "counts": counts}
