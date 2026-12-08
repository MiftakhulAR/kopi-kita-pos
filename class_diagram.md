# Class diagram (Q1)

GitHub and VS Code (with a Mermaid preview) draw this diagram directly from the text below.

```mermaid
classDiagram
    class MenuItem {
        <<abstract>>
        -_code: str
        -_name: str
        -__base_price: float
        -_stock: int
        +unit_price(size) float*
        +category() str*
        +take_stock(qty)
        +set_price(price)
    }
    class Food {
        +unit_price(size) float
        +category() str
    }
    class Drink {
        +LARGE_SURCHARGE = 1.50
        +unit_price(size) float
        +category() str
    }
    class Customer {
        -_cid: str
        -_name: str
        -_is_member: bool
        -__points: int
        +add_points(pts)
    }
    class Order {
        -_order_id: str
        -_lines: list~OrderLine~
        -_discount: float
        -_delivery_fee: float
        -_status: str
        +add_item(item, qty, size)
        +apply_discount(rate)
        +set_delivery_fee(fee)
        +pay(payment)
        +to_record() dict
    }
    class OrderLine {
        <<frozen dataclass>>
        +code: str
        +name: str
        +size: str
        +qty: int
        +unit_price: float
    }
    class Payment {
        <<abstract>>
        -_amount: float
        -_reference: str
        +process()
        +method() str*
        #_authorise() str*
    }
    class CashPayment
    class QRPayment
    class EWalletPayment

    MenuItem <|-- Food
    MenuItem <|-- Drink
    Payment <|-- CashPayment
    Payment <|-- QRPayment
    Payment <|-- EWalletPayment
    Customer "1" -- "*" Order : places
    Order "1" *-- "1..*" OrderLine : contains
    Order "1" --> "0..1" Payment : paid by
    Order ..> MenuItem : uses in add_item()
```
