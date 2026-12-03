"""Q3 - Small rule engine (Prolog-style facts, rules, queries) written in Python.

Facts are tuples like ("member", "C01"). Strings starting with "?" are variables.
Queries are answered by unification (matching a pattern against facts) and
backtracking over the body goals of each rule.
"""
from dataclasses import dataclass
from typing import Callable

RULE_TEXT = [
    "discount(O, C)  :- order_of(O, C), member(C), order_total(O, T), T > 50.",
    "free_drink(C)   :- member(C), points(C, P), P >= 100.",
    "restock(I)      :- stock(I, S), S < 5.",
    "vip(C)          :- spend_today(C, S), S >= 50.",
    "free_delivery(O):- delivery(O), distance(O, D), D < 3.",
]

# The same five rules in plain words for a new cashier: (title, when it applies, what the cashier does)
RULE_GUIDE = [
    ("Member discount 10%",
     "The customer is a member and the order is more than RM50 (before delivery).",
     "Nothing. Type the member's name and the discount appears on the ticket by itself."),
    ("Free drink reward",
     "A member has 100 points or more (1 point for every RM1 spent).",
     "Tell the customer they can claim a free drink."),
    ("Low-stock alert",
     "An item has fewer than 5 left.",
     "Open Menu & Stock and use Receive stock when new stock arrives."),
    ("VIP customer today",
     "A customer has spent RM50 or more in total.",
     "Greet them as a VIP. No change to the price."),
    ("Free delivery",
     "A delivery is less than 3 km from the cafe. Otherwise the fee is RM5.",
     "Nothing. Drop the pin on the map and the fee is worked out by itself."),
]


def is_var(x):
    return isinstance(x, str) and x.startswith("?")


def unify(pattern, fact, env):
    """Return the extended bindings if pattern matches fact, else None."""
    if len(pattern) != len(fact):
        return None
    env = dict(env)
    for p, f in zip(pattern, fact):
        if is_var(p):
            if p in env and env[p] != f:
                return None
            env[p] = f
        elif p != f:
            return None
    return env


def substitute(pattern, env):
    return tuple(env.get(x, x) if is_var(x) else x for x in pattern)


@dataclass(frozen=True)
class Rule:
    head: tuple
    body: tuple
    guard: Callable[[dict], bool] = lambda env: True


RULES = (
    Rule(("discount", "?O", "?C"),
         (("order_of", "?O", "?C"), ("member", "?C"), ("order_total", "?O", "?T")),
         lambda e: e["?T"] > 50),
    Rule(("free_drink", "?C"),
         (("member", "?C"), ("points", "?C", "?P")),
         lambda e: e["?P"] >= 100),
    Rule(("restock", "?I"),
         (("stock", "?I", "?S"),),
         lambda e: e["?S"] < 5),
    Rule(("vip", "?C"),
         (("spend_today", "?C", "?S"),),
         lambda e: e["?S"] >= 50),
    Rule(("free_delivery", "?O"),
         (("delivery", "?O"), ("distance", "?O", "?D")),
         lambda e: e["?D"] < 3),
)


class KnowledgeBase:
    def __init__(self, facts, rules=RULES):
        self.facts = tuple(facts)
        self.rules = rules

    def _solve(self, goals, env):
        if not goals:
            yield env
            return
        for fact in self.facts:
            new_env = unify(substitute(goals[0], env), fact, env)
            if new_env is not None:
                yield from self._solve(goals[1:], new_env)

    def ask(self, goal):
        """Return a list of variable bindings that make goal true ([] = false)."""
        answers = []
        for fact in self.facts:  # plain facts, e.g. member(?C)
            answer = unify(goal, fact, {})
            if answer is not None and answer not in answers:
                answers.append(answer)
        for rule in self.rules:
            if rule.head[0] != goal[0]:
                continue
            for env in self._solve(rule.body, {}):
                if not rule.guard(env):
                    continue
                answer = unify(goal, substitute(rule.head, env), {})
                if answer is not None and answer not in answers:
                    answers.append(answer)
        return answers


def build_kb(menu, customers, orders, spend_today):
    """Turn OOP objects + functional output into logic facts."""
    facts = []
    for c in customers.values():
        facts.append(("points", c.cid, c.points))
        if c.is_member:
            facts.append(("member", c.cid))
    for o in orders:
        rec = o.to_record()
        facts += [("order_of", rec["order_id"], rec["customer_id"]),
                  ("order_total", rec["order_id"], rec["subtotal"])]
        if rec["order_type"] == "DELIVERY":
            facts += [("delivery", rec["order_id"]), ("distance", rec["order_id"], rec["distance_km"])]
    facts += [("stock", i.code, i.stock) for i in menu.values()]
    facts += [("spend_today", cid, amount) for cid, amount in spend_today.items()]
    return KnowledgeBase(facts)
