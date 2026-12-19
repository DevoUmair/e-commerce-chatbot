"""Styling and HTML rendering for the Streamlit page."""
from html import escape
from urllib.parse import parse_qs, urlsplit

import pandas as pd

CSS = """
<style>
#MainMenu, footer, [data-testid="stAppDeployButton"] {display: none;}
.block-container {max-width: 960px; padding-top: 3.5rem;}
.hero {background: linear-gradient(120deg, #1e3a8a, #2563eb 60%, #7c3aed); color: #fff;
       border-radius: 18px; padding: 1.6rem 1.8rem; margin-bottom: 1.2rem;}
.hero h1 {color: #fff; font-size: 1.9rem; margin: 0; padding: 0;}
.hero p {margin: .35rem 0 0; opacity: .9;}
.badge {display: inline-block; font-size: .72rem; font-weight: 600; padding: .1rem .6rem;
        border-radius: 999px; background: #e0e7ff; color: #3730a3; margin-bottom: .4rem;}
.grid {display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: .75rem;
       margin: .4rem 0 .6rem;}
.card {display: flex; flex-direction: column; gap: .45rem; background: #fff; color: #0f172a;
       border: 1px solid #e2e8f0; border-radius: 14px; padding: .9rem;}
.card:hover {border-color: #2563eb; box-shadow: 0 6px 18px rgba(37, 99, 235, .12);}
.brand {font-size: .72rem; font-weight: 700; letter-spacing: .06em; color: #64748b;
        text-transform: uppercase;}
.title {font-size: .9rem; line-height: 1.35; min-height: 2.45rem; display: -webkit-box;
        -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;}
.price {font-size: 1.2rem; font-weight: 700;}
.mrp {font-size: .82rem; color: #94a3b8; text-decoration: line-through; margin-left: .4rem;}
.off {font-size: .82rem; color: #15803d; font-weight: 700; margin-left: .4rem;}
.rating {font-size: .8rem; color: #475569;}
.card a {margin-top: auto; text-align: center; background: #2563eb; color: #fff !important;
         text-decoration: none; border-radius: 8px; padding: .4rem; font-size: .85rem;
         font-weight: 600;}
</style>
"""


def list_price(price: float, discount: float) -> int | None:
    """Price before discount, or None when there is no usable discount."""
    if pd.isna(discount) or not 0 < discount < 1:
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


def _text(value) -> str:
    # "$" would otherwise start a LaTeX block in Streamlit markdown.
    return escape(str(value)).replace("$", "&#36;")


def product_card(product: dict) -> str:
    price = product["price"]
    discount = product.get("discount")
    original = list_price(price, discount)
    offer = (
        f'<span class="mrp">₹{original:,}</span><span class="off">{discount:.0%} off</span>'
        if original
        else ""
    )
    rating = product.get("avg_rating")
    total = product.get("total_ratings")
    stars = "No ratings yet"
    if pd.notna(rating) and rating > 0:
        stars = f"⭐ {rating:.1f}"
        if pd.notna(total):
            stars += f" · {int(total):,} ratings"
    # Kept on one line so markdown does not treat indented HTML as a code block.
    return (
        '<div class="card">'
        f'<div class="brand">{_text(product.get("brand", ""))}</div>'
        f'<div class="title">{_text(product["title"])}</div>'
        f'<div><span class="price">₹{price:,.0f}</span>{offer}</div>'
        f'<div class="rating">{stars}</div>'
        f'<a href="{escape(short_link(product["product_link"]))}" target="_blank" '
        'rel="noopener">View product</a>'
        "</div>"
    )


def product_grid(products: list[dict]) -> str:
    return f'<div class="grid">{"".join(map(product_card, products))}</div>'
