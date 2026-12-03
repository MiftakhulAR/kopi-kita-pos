"""Q1 - OOP core: MenuItem (Food, Drink), Customer, Order, Payment (Cash, QR, E-wallet)."""
import secrets
from abc import ABC, abstractmethod
from dataclasses import dataclass

ORDER_TYPES = ("DINE_IN", "TAKEAWAY", "DELIVERY")


class MenuItem(ABC):
    """Abstract base class for every item on the cafe menu."""

    def __init__(self, code: str, name: str, base_price: float, stock: int):
        if base_price <= 0 or stock < 0:
            raise ValueError("price must be > 0 and stock must be >= 0")
        self._code = code
        self._name = name
        self.__base_price = base_price  # name-mangled: hidden from outside code
        self._stock = stock

    @property
    def code(self):
        return self._code

    @property
    def name(self):
        return self._name

    @property
    def base_price(self):
        return self.__base_price

    @property
    def stock(self):
        return self._stock

    # setters: the only way to change an item, so the checks always run (encapsulation)
    def rename(self, name: str) -> None:
        if not name.strip():
            raise ValueError("Name cannot be empty.")
        self._name = name.strip()

    def set_price(self, price: float) -> None:
        if price <= 0:
            raise ValueError("Price must be more than RM0.")
        self.__base_price = round(price, 2)

    def set_stock(self, qty: int) -> None:
        if qty < 0:
            raise ValueError("Stock cannot be negative.")
        self._stock = qty

    def take_stock(self, qty: int) -> None:
        if qty <= 0 or qty > self._stock:
            raise ValueError(f"Not enough stock for {self._name} (left: {self._stock}).")
        self._stock -= qty

    @abstractmethod
    def category(self) -> str: ...

    @abstractmethod
    def unit_price(self, size: str = "R") -> float: ...

    def __str__(self):
        return (f"{self._code:<4} {self._name:<18} {self.category():<6} "
                f"RM{self.unit_price():>6.2f}  stock={self._stock}")


class Food(MenuItem):
    def category(self):
        return "Food"

    def unit_price(self, size="R"):
        if size not in ("R", "L"):
            raise ValueError("Size must be R (regular) or L (large).")
        return self.base_price  # food comes in one size only


class Drink(MenuItem):
    LARGE_SURCHARGE = 1.50

    def category(self):
        return "Drink"

    def unit_price(self, size="R"):
        if size not in ("R", "L"):
            raise ValueError("Size must be R (regular) or L (large).")
        return self.base_price + (self.LARGE_SURCHARGE if size == "L" else 0.0)


class Customer:
    def __init__(self, cid: str, name: str, is_member: bool = False, points: int = 0, phone: str = ""):
        self._cid = cid
        self._name = name
        self._is_member = is_member
        self.__points = points
        self._phone = phone

    @property
    def phone(self):
        return self._phone

    def set_phone(self, phone: str) -> None:
        self._phone = phone

    @property
    def cid(self):
        return self._cid

    @property
    def name(self):
        return self._name

    @property
    def is_member(self):
        return self._is_member

    @property
    def points(self):
        return self.__points

    def add_points(self, pts: int) -> None:
        if pts < 0:
            raise ValueError("points cannot be negative")
        self.__points += pts

    def __str__(self):
        kind = "Member" if self._is_member else "Guest"
        return f"{self._cid:<4} {self._name:<10} {kind:<7} points={self.__points}"


class Payment(ABC):
    """Abstract payment. Simulated only: no real money is handled."""

    def __init__(self, amount: float, reference: str | None = None):
        if amount < 0:
            raise ValueError("amount cannot be negative")
        self._amount = round(amount, 2)
        self._reference = reference

    @property
    def amount(self):
        return self._amount

    @property
    def reference(self):
        return self._reference

    def change(self) -> float:
        return 0.0

    def paid(self) -> float:
        return self._amount

    @abstractmethod
    def method(self) -> str: ...

    @abstractmethod
    def _authorise(self) -> str: ...

    def process(self) -> None:
        if self._reference is None:
            self._reference = self._authorise()  # polymorphic per payment type


class CashPayment(Payment):
    def __init__(self, amount, tendered, reference=None):
        super().__init__(amount, reference)
        self._tendered = round(float(tendered), 2)

    def method(self):
        return "CASH"

    def _authorise(self):
        if self._tendered < self._amount:
            raise ValueError(f"Cash received RM{self._tendered:.2f} is less than total RM{self._amount:.2f}.")
        return "CASH"

    def paid(self):
        return self._tendered

    def change(self):
        return round(self._tendered - self._amount, 2)


class QRPayment(Payment):
    def method(self):
        return "QR"

    def _authorise(self):
        return f"QR-{secrets.randbelow(10**8):08d}"  # simulated DuitNow QR transfer reference


class EWalletPayment(Payment):
    def method(self):
        return "EWALLET"

    def _authorise(self):
        return f"EW-{secrets.token_hex(5).upper()}"  # simulated QR transaction id


def make_payment(method: str, amount: float, tendered=None) -> Payment:
    if method == "CASH":
        return CashPayment(amount, amount if tendered is None else tendered)
    if method == "QR":
        return QRPayment(amount)
    if method == "EWALLET":
        return EWalletPayment(amount)
    raise ValueError("Payment method must be CASH, QR or EWALLET.")


@dataclass(frozen=True)
class OrderLine:
    """Immutable line record - safe to hand to the functional module."""
    code: str
    name: str
    category: str
    size: str
    qty: int
    unit_price: float

    @property
    def amount(self):
        return self.qty * self.unit_price


class Order:
    _next_no = 1  # class-level counter; advanced only when an order is paid

    def __init__(self, customer: Customer, order_type: str = "DINE_IN", order_id: str | None = None):
        if order_type not in ORDER_TYPES:
            raise ValueError(f"Order type must be one of {', '.join(ORDER_TYPES)}.")
        self._order_id = order_id or f"O{Order._next_no:03d}"
        self._customer = customer
        self._order_type = order_type
        self._lines = []
        self._items = []          # (MenuItem, qty) - stock is taken only on payment
        self._discount = 0.0
        self._delivery = None     # {"address", "lat", "lng", "distance_km"}
        self._delivery_fee = 0.0
        self._payment = None
        self._status = "OPEN"

    @property
    def order_id(self):
        return self._order_id

    @property
    def customer(self):
        return self._customer

    @property
    def order_type(self):
        return self._order_type

    @property
    def delivery(self):
        return self._delivery

    @property
    def payment(self):
        return self._payment

    @property
    def status(self):
        return self._status

    def _reserved(self, item):
        return sum(q for i, q in self._items if i is item)

    def add_item(self, item: MenuItem, qty: int = 1, size: str = "R") -> None:
        if self._status != "OPEN":
            raise ValueError("order already paid")
        price = item.unit_price(size)  # polymorphic: Food vs Drink pricing
        if qty <= 0 or qty + self._reserved(item) > item.stock:
            raise ValueError(f"Not enough stock for {item.name} (left: {item.stock}).")
        self._items.append((item, qty))
        self._lines.append(OrderLine(item.code, item.name, item.category(), size, qty, price))

    def set_delivery(self, address: str, lat: float, lng: float, distance_km: float) -> None:
        if self._order_type != "DELIVERY":
            raise ValueError("only delivery orders have an address")
        self._delivery = {"address": address, "lat": lat, "lng": lng, "distance_km": round(distance_km, 2)}

    def set_delivery_fee(self, fee: float) -> None:
        self._delivery_fee = round(fee, 2)

    def subtotal(self) -> float:
        return round(sum(line.amount for line in self._lines), 2)

    def apply_discount(self, rate: float) -> None:
        if not 0 <= rate < 1:
            raise ValueError("rate must be between 0 and 1")
        self._discount = round(self.subtotal() * rate, 2)

    def total(self) -> float:
        return round(self.subtotal() - self._discount + self._delivery_fee, 2)

    def pay(self, payment: Payment | None = None) -> None:
        if self._status != "OPEN":
            raise ValueError("order already paid")
        if not self._lines:
            raise ValueError("cannot pay an empty order")
        payment = payment or CashPayment(self.total(), self.total())
        if abs(payment.amount - self.total()) > 0.005:
            raise ValueError("payment amount does not match order total")
        for item, _ in self._items:  # re-check before changing anything
            if self._reserved(item) > item.stock:
                raise ValueError(f"Not enough stock for {item.name} (left: {item.stock}).")
        payment.process()            # may raise (e.g. not enough cash) -> nothing changed yet
        for item, qty in self._items:
            item.take_stock(qty)
        self._payment = payment
        self._status = "PAID"
        Order._next_no = max(Order._next_no, int(self._order_id[1:]) + 1)
        if self._customer.is_member:
            self._customer.add_points(int(self.total()))  # 1 point per RM1

    @classmethod
    def restore(cls, order_id, customer, order_type, lines, discount, delivery, delivery_fee, payment):
        """Rebuild a paid order loaded from the database (no stock or points change)."""
        o = cls(customer, order_type, order_id)
        o._lines = list(lines)
        o._discount = discount
        o._delivery = delivery
        o._delivery_fee = delivery_fee
        o._payment = payment
        o._status = "PAID"
        cls._next_no = max(cls._next_no, int(order_id[1:]) + 1)
        return o

    def to_record(self) -> dict:
        """Plain data snapshot used by the functional and logic modules."""
        return {
            "order_id": self._order_id,
            "customer_id": self._customer.cid,
            "order_type": self._order_type,
            "lines": tuple(self._lines),
            "subtotal": self.subtotal(),
            "discount": self._discount,
            "delivery_fee": self._delivery_fee,
            "distance_km": self._delivery["distance_km"] if self._delivery else None,
            "total": self.total(),
            "payment_method": self._payment.method() if self._payment else None,
            "status": self._status,
        }

    def __str__(self):
        head = f"{self._order_id} [{self._status}] {self._customer.name} ({self._order_type})"
        body = "\n".join(f"   {l.qty} x {l.name} ({l.size}) @RM{l.unit_price:.2f} = RM{l.amount:.2f}"
                         for l in self._lines)
        foot = (f"   subtotal RM{self.subtotal():.2f} | discount RM{self._discount:.2f} "
                f"| delivery RM{self._delivery_fee:.2f} | total RM{self.total():.2f}")
        return f"{head}\n{body}\n{foot}"
