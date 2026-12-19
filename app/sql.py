"""Product chain: turn a question into SQL, run it read-only and return the rows."""
import re
import sqlite3
from contextlib import closing

import pandas as pd

from config import DB_PATH, complete

SQL_PROMPT = """You write SQLite queries for a shoe catalogue.

<schema>
table: product
  product_link  TEXT     link to the product page
  title         TEXT     product name
  brand         TEXT     brand name
  price         INTEGER  selling price in Indian Rupees, discount already applied
  discount      REAL     fraction off the list price (0.1 means 10 percent off)
  avg_rating    REAL     average rating from 0 to 5
  total_ratings INTEGER  number of ratings
</schema>

Rules:
- Match text case-insensitively with LIKE and % wildcards. Never use ILIKE.
- There are no colour, size or category columns. Search the title for words such as colour, gender or style.
- For product searches use SELECT * and honour any requested order and limit.
- For counts or averages, select the aggregate instead.
- Write exactly one SELECT statement, placed between <SQL></SQL> tags, with nothing else."""

SUMMARY_PROMPT = """Answer the question in one or two plain sentences using only the data given.
Use "Rs." for money. Do not mention data, rows or queries."""


def extract_sql(text: str) -> str | None:
    match = re.search(r"<SQL>(.*?)</SQL>", text, re.DOTALL | re.IGNORECASE)
    return match.group(1).strip() if match else None


def run_query(query: str) -> pd.DataFrame:
    """Run a model-written query. Only SELECT on a read-only connection is allowed."""
    if not query.lstrip().upper().startswith("SELECT"):
        raise ValueError("Only SELECT queries are allowed")
    with closing(sqlite3.connect(f"{DB_PATH.as_uri()}?mode=ro", uri=True)) as conn:
        return pd.read_sql_query(query, conn)


def generate_sql(question: str) -> str | None:
    reply = complete(
        [{"role": "system", "content": SQL_PROMPT}, {"role": "user", "content": question}]
    )
    return extract_sql(reply)


def summarise(question: str, rows: pd.DataFrame) -> str:
    data = rows.head(20).to_dict(orient="records")
    return complete(
        [
            {"role": "system", "content": SUMMARY_PROMPT},
            {"role": "user", "content": f"Question: {question}\nData: {data}"},
        ]
    )
