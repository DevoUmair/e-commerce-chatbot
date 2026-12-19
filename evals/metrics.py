"""Scoring functions. Each check returns True or False."""
import sqlite3
from contextlib import closing


def where(filters: dict) -> tuple[str, list]:
    rules = {
        "brand": ("brand LIKE ?", lambda v: f"%{v}%"),
        "keyword": ("title LIKE ?", lambda v: f"%{v}%"),
        "min_price": ("price >= ?", float),
        "max_price": ("price <= ?", float),
        "min_rating": ("avg_rating >= ?", float),
        "above_rating": ("avg_rating > ?", float),
        "min_discount": ("discount >= ?", float),
        "above_discount": ("discount > ?", float),
    }
    used = [(rules[k][0], rules[k][1](v)) for k, v in filters.items() if k in rules]
    return " AND ".join(sql for sql, _ in used) or "1", [value for _, value in used]


def matching_rows(db_path, filters: dict) -> list[dict]:
    clause, params = where(filters)
    with closing(sqlite3.connect(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        return [dict(r) for r in conn.execute(f"SELECT * FROM product WHERE {clause}", params)]


def products_correct(db_path, filters: dict, products: list[dict]) -> bool:
    """Every product satisfies the filters, the amount is right and the order is honoured."""
    truth = matching_rows(db_path, filters)
    if not truth:
        return not products
    valid = {row["product_link"] for row in truth}
    if not products or any(p["product_link"] not in valid for p in products):
        return False
    limit = filters.get("limit")
    if limit and len(products) != min(limit, len(truth)):
        return False
    sort = filters.get("sort")
    if sort:
        column = sort.lstrip("-")
        best = sorted((r[column] for r in truth), reverse=sort.startswith("-"))[: len(products)]
        return sorted(p[column] for p in products) == sorted(best)
    return True


def has_fact(text: str, facts: list[str]) -> bool:
    clean = text.lower()
    for dash in "\u2010\u2011\u2012\u2013\u2014":
        clean = clean.replace(dash, "-")
    clean = clean.replace("\u202f", " ").replace("\u00a0", " ").replace("-day", " day").replace("-hour", " hour")
    return any(fact.lower() in clean for fact in facts)


def retrieval_scores(ranked: list[int], relevant: list[int]) -> tuple[float, float]:
    """recall@k and reciprocal rank for one query."""
    recall = len(set(ranked) & set(relevant)) / len(relevant)
    rank = next((i + 1 for i, item in enumerate(ranked) if item in relevant), None)
    return recall, 1 / rank if rank else 0.0
