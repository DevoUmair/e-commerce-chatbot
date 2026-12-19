"""Prepare catalogue rows for the browser."""
from urllib.parse import parse_qs, urlsplit


def list_price(price: float, discount: float | None) -> int | None:
    """Price before discount, or None when there is no usable discount."""
    if discount is None or not 0 < discount < 1:
        return None
    return round(price / (1 - discount))


def short_link(url: str) -> str:
    """Drop tracking parameters, and refuse anything that isn't an https link."""
    parts = urlsplit(str(url))
    if parts.scheme != "https":
        return "#"
    pid = parse_qs(parts.query).get("pid")
    query = f"?pid={pid[0]}" if pid else ""
    return f"https://{parts.netloc}{parts.path}{query}"


def product(row: dict) -> dict:
    return {
        "id": row["index"],
        "title": row["title"],
        "brand": row["brand"],
        "price": row["price"],
        "list_price": list_price(row["price"], row["discount"]),
        "discount": row["discount"],
        "rating": row["avg_rating"],
        "ratings": row["total_ratings"],
        "link": short_link(row["product_link"]),
    }
