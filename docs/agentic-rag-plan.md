# Agentic RAG upgrade plan

## Goal

Turn the two-route chatbot into an agent that picks tools, checks what it retrieved, reviews its own answer and is measured by repeatable evaluations.

## Where it falls short today

| Today | Limit |
| --- | --- |
| Semantic router picks `faq` or `sql` | A question needing both gets half an answer |
| No conversation memory | "Show cheaper ones" does not work |
| FAQ retrieval is top-2 vector search | No relevance check, weak on exact terms |
| One SQL attempt | A bad or empty query is not retried |
| No evaluation | No way to tell whether a change helped |

## Target flow

```mermaid
flowchart TD
    Q[User question + history] --> A[Agent: plan and pick tools]
    A --> T1[search_products]
    A --> T2[search_policies]
    A --> T3[compare_products]
    T1 & T2 & T3 --> G{Results good enough?}
    G -- No, rewrite query --> A
    G -- Yes --> D[Draft answer]
    D --> E{Evaluator: grounded and complete?}
    E -- No, with feedback --> D
    E -- Yes --> R[Answer with sources]
```

## Phases

Build in this order. Each phase leaves a working app.

### Phase 0: Baseline evaluation

Do this first, so later phases can be compared with today's bot.

- A golden set of about 60 questions: policy, product, mixed, follow-up, out of scope.
- Each entry holds the expected tool, expected FAQ ids or SQL result, and key facts.
- `evals/run.py` prints a score table and saves it as JSON.

**Done when:** today's bot has recorded baseline scores.

### Phase 1: Tool calling

- Replace the router with a tool-calling loop using Groq's native tool support.
- Tools: `search_products(brand, max_price, min_rating, keywords, sort, limit)`, `search_policies(query)`, `compare_products(ids)`.
- Arguments are validated with Pydantic and turned into parameterised SQL. Free-form SQL stays only as a fallback, read-only.
- At most 5 tool steps per question; tool errors go back to the model so it can correct itself.
- Keep the last few turns as memory.

**Done when:** mixed and follow-up questions pass, and tool choice is at least 90% correct.

### Phase 2: Better retrieval

Measure each step and keep it only if the scores improve.

- Expand the FAQ data from 14 rows to longer policy documents, then chunk them.
- Hybrid search: BM25 plus vectors, merged with reciprocal rank fusion.
- Cross-encoder reranker.
- Query rewriting for follow-ups and vague questions.
- Metadata filters and a persistent Chroma store.

**Done when:** recall@5 and MRR beat the Phase 0 baseline.

### Phase 3: Corrective RAG

- Grade retrieved passages for relevance.
- If they are weak, rewrite the query and search once more.
- If still weak, say so and do not guess.
- For empty product results, relax one filter and tell the user which one.

**Done when:** unanswerable questions are declined, not invented.

### Phase 4: Evaluator-optimizer

- An evaluator prompt scores the draft on grounding, completeness and relevance, returning structured output.
- Below the threshold, the generator revises using the feedback, at most twice.
- Check prices and ratings in code against tool results; a model is not needed for that.
- Run the evaluator only for text answers, not plain product lists, to save calls.

**Done when:** faithfulness improves without median latency more than doubling.

### Phase 5: Observability and UI

- Log each step: tool, arguments, latency, tokens.
- Show an "agent steps" panel and source citations in the app.
- Thumbs up/down, with failures added to the golden set.
- Run the unit tests and a small eval subset in CI.

## Metrics

| Area | Metric |
| --- | --- |
| Retrieval | recall@5, MRR |
| Tools | correct tool and arguments |
| SQL | result matches expected rows |
| Answers | faithfulness, relevance |
| Cost | median and p95 latency, tokens per question |

## Proposed layout

```text
app/
  agent/    loop.py, tools.py, memory.py, evaluator.py
  rag/      ingest.py, retriever.py, reranker.py, grader.py
  ui/       cards.py, styles.py
  main.py
evals/      golden_set.jsonl, run.py, metrics.py
tests/
```

## Choices

- **Plain Python loop first, not LangGraph.** You see how each part works. LangGraph is a sensible later port if you want it on your CV.
- **Single agent, not multi-agent.** Three tools do not justify more.
- **Own metrics first, RAGAS optional.** Fewer dependencies.

## Risks

- More model calls per question can hit Groq rate limits. Cap the steps and cache evaluation runs.
- The reranker adds memory use. This machine has 7.8 GB, so choose a small one (`ms-marco-MiniLM-L-6-v2`).
- An LLM judge can be wrong. Spot-check its scores by hand.
- The product table has no size or colour columns, so those questions stay approximate.
