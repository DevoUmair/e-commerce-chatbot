import pandas as pd
from pathlib import Path
import chromadb
from chromadb.utils import embedding_functions
from groq import Groq
from dotenv import load_dotenv
import os


faqs_path = Path(__file__).parent / "resources" / "faq_data.csv"
collection_name_faqs = "faqs"
dotenv_path = Path(__file__).resolve().parent.parent / ".env"

load_dotenv(dotenv_path)

chroma_client = chromadb.Client()  
groq_client = Groq()   


ef = embedding_functions.SentenceTransformerEmbeddingFunction(
    model_name="all-MiniLM-L6-v2"
)

def ingest_faq_data(faqs):
    if collection_name_faqs not in [c.name for c in chroma_client.list_collections()]:
        collection = chroma_client.get_or_create_collection(
            name=collection_name_faqs,
            embedding_function=ef
        )
        df = pd.read_csv(faqs)
        docs = df['question'].tolist()
        metadata = [{'answer' : ans} for ans in df['answer'].to_list()]
        ids = [f"id_{i}" for i in range(len(docs)) ] 

        collection.add(
            documents=docs,
            metadatas=metadata,
            ids = ids
        )
        print(f"Collection {collection_name_faqs} created and data ingested.")
    else:
        print(f"Collection {collection_name_faqs} already exists.")

def get_relevant_faqs(query):
    collection = chroma_client.get_collection(name=collection_name_faqs)
    results = collection.query(
        query_texts=[query],
        n_results=2
    )
    return results

def faq_chain(query):
    results= get_relevant_faqs(query)
    context = ''.join([r.get('answer') for r in results['metadatas'][0]])
    answer = generate_answer(query, context)
    return answer

def generate_answer(query , context):
    prompt = F'''Given the quetion and context below. generate the answer based on the context only.
    if you don't find the answer in the context, say "I don't know".
    Do not make things up.

    QUESTION: {query}
    CONTEXT: {context}

    '''

    chat_completion = groq_client.chat.completions.create(
        messages=[
            {
                "role": "user",
                "content": prompt

            },

        ],
        model=os.environ['GROQ_MODEL'],
    )
    return chat_completion.choices[0].message.content


if __name__ == "__main__":
    ingest_faq_data(faqs_path)
    query = "Do you take cash as a a payment method?"

    # results= get_relevant_faqs(query)
    # print("Context:", ''.join([r.get('answer') for r in results['metadatas'][0]]))

    answer = faq_chain(query)
    print("Answer:", answer)