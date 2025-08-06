import streamlit as st
from router import router
from faq import ingest_faq_data, faq_chain
from sql import sql_chain
from pathlib import Path

faqs_path = Path(__file__).parent / "resources" / "faq_data.csv"
ingest_faq_data(faqs_path)


def ask(query):
    route = router(query).name

    if route == "faq":
        answer = faq_chain(query)
        return answer
    elif route == "sql":
        answer = sql_chain(query)
        return answer
    else:   
        answer = f"I'm here to help with Flipkart-related queries like products, orders, discounts, or returns. For general knowledge questions, please use a search engine like Google."
        return answer


st.title("Flipkart Chatbot")
query = st.chat_input("Write your message here...")

if "messages" not in st.session_state:
    st.session_state["messages"] = []

for message in st.session_state["messages"]:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])


if query:
    with st.chat_message("user"):
        st.markdown(query)
    st.session_state["messages"].append({"role": "user", "content": query})

    response = ask(query)

    with st.chat_message("assistant"):
        st.markdown(response)
    st.session_state["messages"].append({"role": "assistant", "content": response})