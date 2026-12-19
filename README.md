# 👟 ShopAssist: e-commerce chatbot

An agentic RAG proof of concept that answers store-policy questions and searches a catalogue of about 900 shoes. It uses tool calling with gpt-oss on Groq, ChromaDB and Streamlit.

This is a learning project and is not affiliated with Flipkart.

## Features

- **Tool-calling agent:** the model chooses between product search, product counts, comparison and policy search, and can use several for one question.
- **Chat memory:** follow-ups such as "only the ones under 1500" use the recent conversation.
- **Safe tools:** arguments are validated with Pydantic and run as parameterised SQL on a read-only connection.
- **Guardrails:** at most 5 tool rounds, and an answer that claims results without searching is sent back.
- **UI:** product cards, catalogue stats, example questions and an optional view of the agent's steps.
- **Evaluation:** 57 scored test questions.

## Architecture

```mermaid
flowchart LR
    Q[Question + recent chat] --> A[Agent]
    A <--> S[search / count / compare products]
    A <--> P[search store policies]
    S --- DB[(SQLite)]
    P --- V[(ChromaDB)]
    A --> R[Answer + product cards]
```

## Setup

Requires Python 3.11 and a [Groq API key](https://console.groq.com/keys).

```bash
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env          # macOS/Linux: cp .env.example .env
```

Put your key in `.env`, then run from the project root:

```bash
streamlit run app/main.py
```

The first start downloads the embedding model, so it takes longer.

## Example questions

- Top 6 Puma shoes under Rs. 3000
- Nike running shoes rated above 4.5
- How many Campus shoes are there?
- What is the return policy?
- Is cash on delivery available?

## Tests and evaluation

```bash
python -m unittest discover -s tests
python evals/run.py --bot agent
python evals/run.py --bot router
```

`router` is the earlier fixed-route version, kept for comparison. The evaluation saves after each question; if a Groq daily limit stops it, run the same command later to continue.

| Category | Router baseline (gpt-oss-20b) |
| --- | --- |
| Policy | 10/15 |
| Product search | 14/15 |
| Counts and empty results | 5/7 |
| Mixed | 0/6 |
| Follow-up | 1/6 |
| Out of scope | 8/8 |
| **Total** | **38/57** |

A full agent score has not been recorded yet.

## Project structure

```text
app/
  main.py       Streamlit page
  agent.py      Tool-calling loop and memory
  tools.py      Tool definitions and validation
  faq.py        Policy retrieval
  ui.py         Styles and product cards
  config.py     Paths, settings and the Groq client
  chatbot.py    Earlier router bot (with router.py and sql.py)
  resources/    FAQ data
evals/          Golden set, metrics and runner
docs/           Upgrade plan
tests/          Unit tests
db.sqlite       Product catalogue
```

## Limitations

- The catalogue has no size or colour columns, so those searches rely on the product title.
- Groq's free tier limits requests per day, and one question uses two or more.

## Roadmap

Phases 0 and 1 of the [agentic RAG upgrade plan](docs/agentic-rag-plan.md) are built. Next: better retrieval, corrective RAG and an evaluator-optimizer.
