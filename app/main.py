"""Streamlit entry point: streamlit run app/main.py"""
import logging
import sqlite3
from contextlib import closing

import pandas as pd
import streamlit as st

from config import DB_PATH, missing_settings
from ui import CSS, product_grid

PAGE_SIZE = 6
EXAMPLES = [
    "Top 6 Puma shoes under Rs. 3000",
    "Nike running shoes rated above 4.5",
    "What is the return policy?",
    "Is cash on delivery available?",
]

st.set_page_config(page_title="ShopAssist · Shoe Store Chatbot", page_icon="👟", layout="centered")
st.markdown(CSS, unsafe_allow_html=True)

missing = missing_settings()
if missing:
    st.error(f"Missing {', '.join(missing)}. Copy `.env.example` to `.env`, fill it in and restart.")
    st.stop()


@st.cache_resource(show_spinner="Loading models, this takes a moment on first run…")
def load_chatbot():
    from agent import ask
    from faq import get_collection

    get_collection()
    return ask


@st.cache_data
def catalogue_stats() -> tuple[int, int, float]:
    with closing(sqlite3.connect(DB_PATH)) as conn:
        return conn.execute(
            "SELECT COUNT(*), COUNT(DISTINCT brand), AVG(avg_rating) FROM product"
        ).fetchone()


def queue(question: str) -> None:
    st.session_state.pending = question


def show_reply(message: dict) -> None:
    if message.get("source"):
        st.markdown(f'<span class="badge">{message["source"]}</span>', unsafe_allow_html=True)
    st.markdown(message["content"])
    products = message.get("products")
    if products:
        st.markdown(product_grid(products[:PAGE_SIZE]), unsafe_allow_html=True)
        if len(products) > PAGE_SIZE:
            with st.expander(f"All {len(products)} results as a table"):
                st.dataframe(
                    pd.DataFrame(products).drop(columns="index", errors="ignore"),
                    hide_index=True,
                    column_config={"product_link": st.column_config.LinkColumn("link", display_text="Open")},
                )
    if message.get("steps") and st.session_state.get("show_steps"):
        with st.expander(f"Agent steps ({len(message['steps'])})"):
            for step in message["steps"]:
                st.code(f"{step['tool']}({step['arguments']})", language="python")


ask = load_chatbot()
st.session_state.setdefault("messages", [])

with st.sidebar:
    st.header("👟 ShopAssist")
    total, brands, rating = catalogue_stats()
    left, right = st.columns(2)
    left.metric("Products", f"{total:,}")
    right.metric("Brands", brands)
    st.metric("Average rating", f"{rating:.1f} / 5")
    st.subheader("Try asking")
    for example in EXAMPLES:
        st.button(example, key=f"side_{example}", on_click=queue, args=(example,), use_container_width=True)
    st.divider()
    st.toggle("Show agent steps", key="show_steps")
    st.button("Clear chat", on_click=st.session_state.messages.clear, use_container_width=True)
    st.caption("A learning project. Not affiliated with Flipkart.")

st.markdown(
    '<div class="hero"><h1>ShopAssist</h1>'
    "<p>Find shoes and get answers about orders, payments and returns.</p></div>",
    unsafe_allow_html=True,
)

typed = st.chat_input("Ask about shoes, orders or returns…")
question = typed or st.session_state.pop("pending", None)

if not st.session_state.messages and not question:
    st.markdown("##### What are you looking for?")
    for column_index, column in enumerate(st.columns(2)):
        for example in EXAMPLES[column_index * 2 : column_index * 2 + 2]:
            column.button(example, key=f"start_{example}", on_click=queue, args=(example,), use_container_width=True)

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        show_reply(message)

if question:
    history = list(st.session_state.messages)
    with st.chat_message("user"):
        st.markdown(question)
    st.session_state.messages.append({"role": "user", "content": question})

    with st.chat_message("assistant"):
        try:
            with st.spinner("Thinking…"):
                reply = ask(question, history)
            message = {
                "role": "assistant",
                "content": reply.text,
                "source": reply.source,
                "products": reply.products,
                "steps": reply.steps,
            }
        except Exception:
            logging.exception("Failed to answer: %s", question)
            message = {"role": "assistant", "content": "Sorry, something went wrong. Please try rephrasing."}
        show_reply(message)
    st.session_state.messages.append(message)
