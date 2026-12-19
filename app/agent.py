"""Tool-calling agent: the model picks tools, reads the results and writes the answer."""
import json
import re

from config import chat
from reply import Reply
from tools import SCHEMAS, run_tool

MAX_STEPS = 5
HISTORY_TURNS = 6

SYSTEM_PROMPT = """You are ShopAssist, the assistant of an online shoe store. Prices are in Indian Rupees.

- Use search_products, count_products or compare_products for anything about shoes. Never invent products.
- Use search_policies for orders, payments, returns, refunds, delivery and offers. Answer only from what it returns.
- A question about both needs both kinds of tool.
- For follow-ups, keep the earlier filters unless the user changes them, and search again.
  Earlier results are never enough: call a tool in this turn before saying anything about products.
- Pass a limit only as large as the user asked for.
- The app shows product cards under your answer, so give a short summary and do not list the products or links.
- Reply to greetings briefly. Politely decline anything unrelated to this store without using tools."""

# An answer that talks about results although no tool ran has made them up.
CLAIMS_RESULTS = re.compile(r"here (are|is)|i found|there are \d|₹|rs\.?\s?\d", re.IGNORECASE)
REMINDER = "You have not called a tool in this turn. Call the right tool now, then answer from its result."

SOURCES = {
    "search_products": "Product search",
    "count_products": "Product search",
    "compare_products": "Comparison",
    "search_policies": "Store FAQ",
}


def build_messages(question: str, history: list[dict]) -> list[dict]:
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for past in history[-HISTORY_TURNS:]:
        messages.append({"role": past["role"], "content": past["content"]})
        if past.get("products"):
            # Lets the model resolve "the second one" or "cheaper than those".
            shown = "; ".join(f"id {p['index']}: {p['title'][:40]} Rs.{p['price']}" for p in past["products"][:6])
            # A separate note, so the model does not copy it into its own answers.
            messages.append({"role": "system", "content": f"Products shown above: {shown}"})
    messages.append({"role": "user", "content": question})
    return messages


def ask(question: str, history: list[dict] | None = None, llm=chat) -> Reply:
    messages = build_messages(question, history or [])
    products: dict[int, dict] = {}
    steps: list[dict] = []
    used: list[str] = []
    reminded = False

    for step in range(MAX_STEPS + 1):
        # The last round gets no tools, which forces an answer.
        message = llm(messages, SCHEMAS if step < MAX_STEPS else None)
        if not message.tool_calls:
            if used or reminded or not CLAIMS_RESULTS.search(message.content or ""):
                break
            reminded = True
            messages += [{"role": "assistant", "content": message.content},
                         {"role": "system", "content": REMINDER}]
            continue
        messages.append({
            "role": "assistant",
            "content": message.content or "",
            "tool_calls": [
                {"id": c.id, "type": "function",
                 "function": {"name": c.function.name, "arguments": c.function.arguments}}
                for c in message.tool_calls
            ],
        })
        for call in message.tool_calls:
            result, rows = run_tool(call.function.name, call.function.arguments)
            products.update({row["index"]: row for row in rows})
            steps.append({"tool": call.function.name, "arguments": call.function.arguments})
            if "error" not in result:
                used.append(call.function.name)
            messages.append({"role": "tool", "tool_call_id": call.id, "content": json.dumps(result)})

    text = re.sub(r"<(think|tool_call)>.*?</\1>", "", message.content or "", flags=re.DOTALL).strip()
    # Counting is reported as a product search: it answers the same kind of question.
    tools = sorted({"search_products" if name == "count_products" else name for name in used})
    sources = dict.fromkeys(SOURCES[name] for name in used)
    return Reply(
        text or "Sorry, I couldn't finish that. Please try asking in a simpler way.",
        source=" + ".join(sources) or None,
        products=list(products.values()),
        tools=tools,
        steps=steps,
    )
