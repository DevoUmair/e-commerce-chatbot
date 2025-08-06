import sqlite3
import pandas as pd
from groq import Groq
import os
from pathlib import Path
from dotenv import load_dotenv
import re

dotenv_path = Path(__file__).resolve().parent.parent / ".env"
db_path = Path(__file__).parent.parent / "db.sqlite"

load_dotenv(dotenv_path)

groq_client = Groq() 

sql_prompt = """You are an expert in understanding the database schema and generating SQL queries for a natural language question asked
pertaining to the data you have. The schema is provided in the schema tags. 
<schema> 
table: product 

fields: 
product_link - string (hyperlink to product)	
title - string (name of the product)	
brand - string (brand of the product)	
price - integer (price of the product in Indian Rupees)	
discount - float (discount on the product. 10 percent discount is represented as 0.1, 20 percent as 0.2, and such.)	
avg_rating - float (average rating of the product. Range 0-5, 5 is the highest.)	
total_ratings - integer (total number of ratings for the product)

</schema>
Make sure whenever you try to search for the brand name, the name can be in any case. 
So, make sure to use %LIKE% to find the brand in condition. Never use "ILIKE". 
Create a single SQL query for the question provided. 
The query should have all the fields in SELECT clause (i.e. SELECT *)

Just the SQL query is needed, nothing more. Always provide the SQL in between the <SQL></SQL> tags."""


# comprehension_prompt = """You are an expert in understanding the context of the question and replying based on the data pertaining to the question provided. You will be provided with Question: and Data:. The data will be in the form of an array or a dataframe or dict. Reply based on only the data provided as Data for answering the question asked as Question. Do not write anything like 'Based on the data' or any other technical words. Just a plain simple natural language response.
# The Data would always be in context to the question asked. For example is the question is “What is the average rating?” and data is “4.3”, then answer should be “The average rating for the product is 4.3”. So make sure the response is curated with the question and data. Make sure to note the column names to have some context, if needed, for your response.
# There can also be cases where you are given an entire dataframe in the Data: field. Always remember that the data field contains the answer of the question asked. All you need to do is to always reply in the following format when asked about a product: 
# Produt title, price in indian rupees, discount, and rating, and then product link. Take care that all the products are listed in list format, one line after the other. Not as a paragraph.
# For example:
# 1. Campus Women Running Shoes: Rs. 1104 (35 percent off), Rating: 4.4 <link>
# 2. Campus Women Running Shoes: Rs. 1104 (35 percent off), Rating: 4.4 <link>
# 3. Campus Women Running Shoes: Rs. 1104 (35 percent off), Rating: 4.4 <link>

# """
comprehension_prompt = """You are an expert in understanding the context of the question and replying based on the data provided. You will be given a Question: and Data:. The data may be in the form of an array, dataframe, or dictionary.

Your job is to reply **only** based on the data given, using **simple, natural language** — avoid technical words or phrases like “Based on the data”. Just give the answer directly.

When answering questions about products, always list them in the following format, one per line:

<index>. <Product title>: Rs. <original price> after <discount percent> discount Rs. <final price>, Rating: <rating> <link>

For example:
1. Campus Women Running Shoes: Rs. 3000 after 35 percent discount Rs. 1950, Rating: 4.4 <link>
2. Adidas Men Sneakers: Rs. 5000 after 20 percent discount Rs. 4000, Rating: 4.3 <link>

- Use `Rs.` for currency.
- Make sure to mention both the original and final price.
- Always present each product on its own line, not as a paragraph.
- If column names help clarify the context, use them to construct a meaningful sentence.

Remember, the Data: field always contains everything you need to answer the Question:. Focus on using that data only and do not assume or add extra information.
"""


def run_query(query):
    print("======= Running SQL Query ========")
    if query.strip().upper().startswith("SELECT"):
        with sqlite3.connect(db_path) as conn:
            df = pd.read_sql_query(query, conn)
            return df

def generate_sql_query(query):
    print("======= Generate SQL Query ========")
    chat_completion = groq_client.chat.completions.create(
        messages=[
            {
                "role": "system",
                "content": sql_prompt

            },
            {
                "role": "user",
                "content": query

            },
        ],
        model=os.environ['GROQ_MODEL'],
        temperature=0.2,
        max_tokens=1024,
    )
    return chat_completion.choices[0].message.content

def data_comprehension(qustion , context):
    print("======= Data Comprehension ========")
    chat_completion = groq_client.chat.completions.create(
        messages=[
            {
                "role": "system",
                "content": comprehension_prompt

            },
            {
                "role": "user",
                "content": f"Question: {qustion}\nData: {context}"

            },
        ],
        model=os.environ['GROQ_MODEL'],
        temperature=0.2,
        # max_tokens=1024,
    )
    return chat_completion.choices[0].message.content

def sql_chain(question):
    print("======= SQL Chain ========")
    sql_query = generate_sql_query(question)
    print(f"Generated SQL Query: {sql_query}")
    pattern = "<SQL>(.*?)</SQL>"
    matches =  re.findall(pattern , sql_query, re.DOTALL)
    if len(matches) == 0:
        return "I'm here to help with Flipkart-related queries like products, orders, discounts, or returns. For general knowledge questions, please use a search engine like Google."
    
    match = matches[0].strip()
    response = run_query(match)
    print(f"SQL Query Response: {response}")
    
    if response is None:
        return "Sorry, no data found for your question."
    
    context = response.to_dict(orient='records')
    answer = data_comprehension(question, context)
    return answer
    
    
if __name__ == "__main__":
    question = "Give all the product have more that 50% discount and average rating more than 4.5 and i am intersted in PUMA shoes"
    answer = sql_chain(question)
    print(answer)
    # sqlQuery = "SELECT * from product where brand LIKE '%nike%'"
    # result = run_query(sqlQuery)
    # print(result.head())