"""The tools the agent can call. Arguments are validated and SQL is parameterised."""
import json
import sqlite3
from contextlib import closing
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from config import DB_PATH

SORTS = {
    "rating": "avg_rating DESC, total_ratings DESC",
    "price_low": "price ASC",
    "price_high": "price DESC",
    "discount": "discount DESC",
    "popularity": "total_ratings DESC",
}


class Filters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    brand: str | None = None
    gender: Literal["men", "women"] | None = None
    keywords: list[str] | None = Field(None, description="Words that must be in the title, e.g. running, black")
    min_price: float | None = None
    max_price: float | None = None
    min_rating: float | None = Field(None, description="Rating of at least this")
    above_rating: float | None = Field(None, description="Rating strictly higher than this")
    min_discount: float | None = Field(None, ge=0, le=1, description="At least this discount, 0.5 = 50%")
    above_discount: float | None = Field(None, ge=0, le=1, description="Strictly more than this discount")


class SearchProducts(Filters):
    """Find shoes in the catalogue. Returns matching products and the total number of matches."""

    sort: Literal["rating", "price_low", "price_high", "discount", "popularity"] | None = None
    limit: int | None = Field(None, ge=1, le=30, description="How many to show, default 6")


class CountProducts(Filters):
    """Count matching shoes and get their price range. Use for 'how many' questions."""


class CompareProducts(BaseModel):
    """Get full details of specific products by id, to compare ones already shown."""

    model_config = ConfigDict(extra="forbid")

    ids: list[int] = Field(min_length=1, max_length=6)


class SearchPolicies(BaseModel):
    """Search store policies: orders, payments, returns, refunds, delivery, offers."""

    model_config = ConfigDict(extra="forbid")

    query: str


def _where(f: Filters) -> tuple[str, list]:
    clauses, params = ["1"], []

    def add(clause: str, value=None):
        clauses.append(clause)
        if value is not None:
            params.append(value)

    if f.brand:
        add("brand LIKE ?", f"%{f.brand.strip()}%")
    if f.gender == "women":
        add("title LIKE '%women%'")
    if f.gender == "men":
        add("title LIKE '%men%' AND title NOT LIKE '%women%'")
    for word in f.keywords or []:
        add("title LIKE ?", f"%{word.strip()}%")
    for value, clause in [
        (f.min_price, "price >= ?"),
        (f.max_price, "price <= ?"),
        (f.min_rating, "avg_rating >= ?"),
        (f.above_rating, "avg_rating > ?"),
        (f.min_discount, "discount >= ?"),
        (f.above_discount, "discount > ?"),
    ]:
        if value is not None:
            add(clause, value)
    return " AND ".join(clauses), params


def _query(sql: str, params: list) -> list[dict]:
    with closing(sqlite3.connect(f"{DB_PATH.as_uri()}?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        return [dict(row) for row in conn.execute(sql, params)]


def search_products(args: SearchProducts) -> tuple[dict, list[dict]]:
    clause, params = _where(args)
    total = _query(f"SELECT COUNT(*) AS n FROM product WHERE {clause}", params)[0]["n"]
    order = SORTS[args.sort or "rating"]
    rows = _query(
        f"SELECT * FROM product WHERE {clause} ORDER BY {order} LIMIT ?", params + [args.limit or 6]
    )
    result = {"total_matches": total, "shown": len(rows), "products": [_brief(r) for r in rows[:8]]}
    if rows:
        # Computed here so the model quotes these figures and does not work them out itself.
        prices = [r["price"] for r in rows]
        result["shown_price_range"] = [min(prices), max(prices)]
    return result, rows


def count_products(args: CountProducts) -> tuple[dict, list[dict]]:
    clause, params = _where(args)
    stats = _query(
        "SELECT COUNT(*) AS count, MIN(price) AS cheapest, MAX(price) AS costliest "
        f"FROM product WHERE {clause}",
        params,
    )[0]
    return stats, []


def compare_products(args: CompareProducts) -> tuple[dict, list[dict]]:
    marks = ",".join("?" * len(args.ids))
    rows = _query(f'SELECT * FROM product WHERE "index" IN ({marks})', list(args.ids))
    # Keep the requested order, so "the first one" matches the first card.
    rows.sort(key=lambda row: args.ids.index(row["index"]))
    return {"products": [_brief(r) for r in rows]}, rows


def search_policies(args: SearchPolicies) -> tuple[dict, list[dict]]:
    from faq import get_collection

    found = get_collection().query(query_texts=[args.query], n_results=3)
    entries = [
        {"question": question, "answer": meta["answer"]}
        for question, meta in zip(found["documents"][0], found["metadatas"][0])
    ]
    return {"entries": entries}, []


def _brief(row: dict) -> dict:
    """The fields the model needs. Links are left out to save tokens."""
    return {
        "id": row["index"], "title": row["title"][:70], "brand": row["brand"], "price": row["price"],
        "discount": row["discount"], "rating": row["avg_rating"], "ratings": row["total_ratings"],
    }


TOOLS = {
    "search_products": (SearchProducts, search_products),
    "count_products": (CountProducts, count_products),
    "compare_products": (CompareProducts, compare_products),
    "search_policies": (SearchPolicies, search_policies),
}

SCHEMAS = [
    {"type": "function",
     "function": {"name": name, "description": model.__doc__, "parameters": model.model_json_schema()}}
    for name, (model, _) in TOOLS.items()
]


def run_tool(name: str, arguments: str) -> tuple[dict, list[dict]]:
    """Run one call. Problems are returned to the model so it can correct itself."""
    if name not in TOOLS:
        return {"error": f"Unknown tool {name}"}, []
    model, function = TOOLS[name]
    try:
        args = model.model_validate(json.loads(arguments or "{}"))
    except ValueError as error:
        return {"error": f"Invalid arguments: {error}"[:500]}, []
    return function(args)
