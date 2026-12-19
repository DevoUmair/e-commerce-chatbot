"""Web server for the chat UI: python app/server.py, then open http://localhost:8000"""
import json
import logging
import queue
import sqlite3
import threading
from contextlib import closing
from pathlib import Path
from typing import Literal

import uvicorn
from fastapi import FastAPI
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from groq import RateLimitError
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

import agent
from config import DB_PATH, missing_settings
from present import product
from tools import CompareProducts, compare_products

WEB_DIR = Path(__file__).parent / "web"
PORT = 8000

app = FastAPI(title="ShopAssist")
# Only answer requests addressed to this computer.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=4000)
    product_ids: list[int] = Field(default_factory=list, max_length=30)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=500)
    history: list[Turn] = Field(default_factory=list, max_length=40)


def to_history(turns: list[Turn]) -> list[dict]:
    """Rebuild the agent's memory. Product details come from the database, not the browser."""
    history = []
    for turn in turns[-agent.HISTORY_TURNS:]:
        entry = {"role": turn.role, "content": turn.content}
        if turn.product_ids:
            rows = compare_products(CompareProducts(ids=turn.product_ids[:6]))[1]
            by_id = {row["index"]: row for row in rows}
            entry["products"] = [by_id[i] for i in turn.product_ids[:6] if i in by_id]
        history.append(entry)
    return history


@app.get("/")
def home():
    return FileResponse(WEB_DIR / "index.html")


@app.get("/api/stats")
def stats():
    with closing(sqlite3.connect(DB_PATH)) as conn:
        total, brands, rating = conn.execute(
            "SELECT COUNT(*), COUNT(DISTINCT brand), AVG(avg_rating) FROM product"
        ).fetchone()
    return {"products": total, "brands": brands, "rating": round(rating, 1)}


@app.post("/api/chat")
def chat(request: ChatRequest):
    """Stream one JSON event per line: tool activity first, then the answer."""
    events: queue.Queue = queue.Queue()

    def work():
        try:
            missing = missing_settings()
            if missing:
                events.put({"type": "error", "text": f"Missing {', '.join(missing)} in the .env file."})
                return
            reply = agent.ask(request.message, to_history(request.history), on_event=events.put)
            events.put({"type": "answer", "text": reply.text, "source": reply.source,
                        "products": [product(row) for row in reply.products]})
        except RateLimitError:
            events.put({"type": "error", "text": "The Groq request limit for this model is used up. Please try again later."})
        except Exception:
            logging.exception("Failed to answer: %s", request.message)
            events.put({"type": "error", "text": "Sorry, something went wrong. Please try rephrasing."})
        finally:
            events.put(None)

    def stream():
        threading.Thread(target=work, daemon=True).start()
        while (event := events.get()) is not None:
            yield json.dumps(event) + "\n"

    return StreamingResponse(stream(), media_type="application/x-ndjson")


if __name__ == "__main__":
    from faq import get_collection

    print("Loading models…")
    get_collection()
    print(f"Open http://localhost:{PORT}")
    uvicorn.run(app, host="127.0.0.1", port=PORT)
