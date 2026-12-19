"""Shared paths, environment variables and the Groq client."""
import json
import os
import re
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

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


def repair_tool_call(generation: str) -> SimpleNamespace | None:
    """Rebuild a tool call Groq rejected for a stray quote or a trailing comma."""
    fixed = re.sub(r'(:\s*(?:-?\d+(?:\.\d+)?|true|false|null))"(?=\s*[,}\]])', r"\1", generation)
    fixed = re.sub(r",(?=\s*[}\]])", "", fixed)
    fixed = re.sub(r'\}"(?=\s*\})', "}", fixed)  # quote between two closing braces
    try:
        call = json.loads(fixed)
        name, arguments = call["name"], json.dumps(call["arguments"])
    except (ValueError, KeyError, TypeError):
        return None
    function = SimpleNamespace(name=name, arguments=arguments)
    return SimpleNamespace(content="", tool_calls=[SimpleNamespace(id="repaired_call", function=function)])


def chat(messages: list[dict], tools: list[dict] | None = None):
    """One agent step. Returns the message, which may contain tool calls."""
    model = os.environ["GROQ_MODEL"]
    options: dict = {"model": model, "messages": messages}
    if tools:
        options["tools"] = tools
    if "gpt-oss" in model:
        options["reasoning_effort"] = "low"

    # Open models sometimes emit a malformed tool call. Repair it, or ask again
    # with more variation so the same mistake is less likely.
    for temperature in (0.2, 0.5, 0.8):
        try:
            response = _client().chat.completions.create(temperature=temperature, **options)
            return response.choices[0].message
        except BadRequestError as error:
            if "tool_use_failed" not in str(error):
                raise
            body = error.body if isinstance(error.body, dict) else {}
            repaired = repair_tool_call(body.get("error", {}).get("failed_generation", ""))
            if repaired:
                return repaired
            failure = error
    raise failure
