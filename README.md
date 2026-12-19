# 👟 ShopAssist: e-commerce chatbot

An agentic RAG proof of concept that answers store-policy questions and searches a catalogue of about 900 shoes. It uses tool calling with gpt-oss on Groq, ChromaDB, FastAPI and a custom HTML, CSS and JavaScript front end.

This is a learning project and is not affiliated with Flipkart.

## Screenshots

**One question, two tools.** The agent searches products and reads the store policy, showing each step.

![Agent using product search and policy search for one question](docs/screenshots/agent-tools.png)

**Follow-ups use the conversation.** "Compare the first two" refers to the shoes already shown.

![Agent comparing two products from the previous answer](docs/screenshots/compare.png)

**Welcome screen**

![ShopAssist welcome screen with suggested questions](docs/screenshots/home.png)

## Features

- **Tool-calling agent:** the model chooses between product search, product counts, comparison and policy search, and can use several for one question.
- **Chat memory:** follow-ups such as "only the ones under 1500" use the recent conversation.
- **Safe tools:** arguments are validated with Pydantic and run as parameterised SQL on a read-only connection.
- **Guardrails:** at most 5 tool rounds, and an answer that claims results without searching, or quotes a price the tools never returned, is sent back.
- **Live agent activity:** each tool call appears as it runs, with its filters and result.
- **Custom web UI:** product cards, suggested follow-ups and a phone layout, with no build step.
- **Evaluation:** 57 scored test questions.

## Architecture

```mermaid
flowchart LR
    Q[Browser] <-- streamed events --> API[FastAPI]
    API --> A[Agent]
    A <--> S[search / count / compare products]
    A <--> P[search store policies]
    S --- DB[(SQLite)]
    P --- V[(ChromaDB)]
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
python app/server.py
```

Then open http://localhost:8000.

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
  server.py     API and web server
  web/          HTML, CSS and JavaScript
  agent.py      Tool-calling loop and memory
  tools.py      Tool definitions and validation
  faq.py        Policy retrieval
  present.py    Prepares products for the browser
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
