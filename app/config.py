"""Shared paths, environment variables and the Groq client."""
import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from groq import BadRequestError, Groq

APP_DIR = Path(__file__).resolve().parent
ROOT_DIR = APP_DIR.parent
DB_PATH = ROOT_DIR / "db.sqlite"
FAQ_PATH = APP_DIR / "resources" / "faq_data.csv"
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"

load_dotenv(ROOT_DIR / ".env")


def missing_settings() -> list[str]:
    return [name for name in ("GROQ_API_KEY", "GROQ_MODEL") if not os.getenv(name)]


@lru_cache(maxsize=1)
def _client() -> Groq:
    return Groq(max_retries=8)


def complete(messages: list[dict], temperature: float = 0.2) -> str:
    """Send a chat completion to Groq and return the reply text."""
    response = _client().chat.completions.create(
        model=os.environ["GROQ_MODEL"],
        messages=messages,
        temperature=temperature,
    )
    return response.choices[0].message.content


def chat(messages: list[dict], tools: list[dict] | None = None):
    """One agent step. Returns the message, which may contain tool calls."""
    model = os.environ["GROQ_MODEL"]
    options: dict = {"model": model, "messages": messages, "temperature": 0.2}
    if tools:
        options["tools"] = tools
    if "gpt-oss" in model:
        options["reasoning_effort"] = "low"
    try:
        response = _client().chat.completions.create(**options)
    except BadRequestError as error:
        # Open models occasionally emit a malformed tool call. One retry usually fixes it.
        if "tool_use_failed" not in str(error):
            raise
        response = _client().chat.completions.create(**options)
    return response.choices[0].message
