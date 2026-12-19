"""FAQ chain: retrieve similar questions from ChromaDB and answer from them."""
from functools import lru_cache

import chromadb
import pandas as pd
from chromadb.utils import embedding_functions

from config import EMBEDDING_MODEL, FAQ_PATH, complete

PROMPT = """Answer the customer's question using only the context below.
If the context does not contain the answer, say you don't know and suggest contacting customer support.
Do not make anything up. Reply in a friendly tone, without mentioning the context.

QUESTION: {question}

CONTEXT:
{context}
"""


@lru_cache(maxsize=1)
def get_collection():
    """Build the in-memory FAQ collection on first use."""
    collection = chromadb.Client().get_or_create_collection(
        name="faqs",
        embedding_function=embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name=EMBEDDING_MODEL
        ),
    )
    faqs = pd.read_csv(FAQ_PATH)
    collection.upsert(
        ids=[f"faq_{i}" for i in range(len(faqs))],
        documents=faqs["question"].tolist(),
        metadatas=[{"answer": answer} for answer in faqs["answer"]],
    )
    return collection


def faq_chain(question: str) -> str:
    matches = get_collection().query(query_texts=[question], n_results=2)
    context = "\n".join(match["answer"] for match in matches["metadatas"][0])
    return complete([{"role": "user", "content": PROMPT.format(question=question, context=context)}])
