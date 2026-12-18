"""Sample order processor with intentional logic and complexity bugs."""


def append_order_item(item: str, cart: list[str] = []) -> list[str]:
    """Mutable default argument bug."""
    cart.append(item)
    return cart


def calculate_discount(price: float, tier: str) -> float:
    """Contains unreachable statement after return."""
    if tier == "gold":
        return price * 0.8
        price = price * 0.5
    return price


def compute_average_order(total: float) -> float:
    """Contains literal division by zero."""
    return total / 0
