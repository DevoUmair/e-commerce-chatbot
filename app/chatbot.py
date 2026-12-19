"""The original fixed-route bot, kept as the evaluation baseline."""
from faq import faq_chain
from reply import Reply
from router import router
from sql import generate_sql, run_query, summarise

OUT_OF_SCOPE = (
    "I can help with shoes in the catalogue and with store policies such as orders, "
    "payments, returns and offers. Try asking about one of those."
)
NO_MATCH = "I couldn't find any shoes matching that. Try a higher budget, another brand or fewer filters."


def ask(question: str) -> Reply:
    route = router(question).name

    if route == "faq":
        return Reply(faq_chain(question), source="Store FAQ", tools=["search_policies"])

    if route == "sql":
        query = generate_sql(question)
        if query is None:
            return Reply(OUT_OF_SCOPE)
        rows = run_query(query)
        if rows.empty:
            return Reply(NO_MATCH, source="Product search", tools=["search_products"])
        if {"title", "price", "product_link"} <= set(rows.columns):
            count = len(rows)
            text = f"I found **{count}** matching product{'s' if count != 1 else ''}."
            return Reply(text, "Product search", rows.to_dict(orient="records"), tools=["search_products"])
        return Reply(summarise(question, rows), source="Product search", tools=["search_products"])

    return Reply(OUT_OF_SCOPE)
