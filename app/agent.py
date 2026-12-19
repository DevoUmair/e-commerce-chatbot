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
- The app already shows a card for every product you retrieved. Never write product names, prices or bullet lists
  of products. Sum them up in one or two sentences. Quote only figures that appear exactly in a tool result.
- Reply to greetings briefly. Politely decline anything unrelated to this store without using tools."""

# An answer that talks about results although no tool ran has made them up.
CLAIMS_RESULTS = re.compile(r"here (are|is)|i found|there are \d|₹|rs\.?\s?\d", re.IGNORECASE)
REMINDER = "You have not called a tool in this turn. Call the right tool now, then answer from its result."

AMOUNT = re.compile(r"(?:₹|\brs\.?)\s*(\d[\d,]*)", re.IGNORECASE)
WRONG_AMOUNTS = "These amounts are not in any tool result: {}. Rewrite the answer using only figures from the results."


def unsupported_amounts(text: str, messages: list[dict]) -> list[str]:
    """Rupee amounts in an answer that appear in neither the tool results nor what the user typed."""
    seen = " ".join(m["content"] for m in messages if m["role"] in ("tool", "user", "system"))
    known = set(re.findall(r"\d+", seen.replace(",", "")))
    return [a for a in AMOUNT.findall(text) if a.replace(",", "") not in known]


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


def describe(result: dict) -> str:
    """One line about a tool result, shown in the live activity trace."""
    if "error" in result:
        return "Invalid request, correcting it"
    if "total_matches" in result:
        return f"{result['total_matches']} matches, showing {result['shown']}"
    if "count" in result:
        return f"{result['count']} shoes found"
    if "entries" in result:
        return f"{len(result['entries'])} policy entries read"
    return f"{len(result.get('products', []))} products compared"


def ask(question: str, history: list[dict] | None = None, llm=chat, on_event=None) -> Reply:
    """Answer one question. on_event receives each tool call as it starts and finishes."""
    notify = on_event or (lambda event: None)
    messages = build_messages(question, history or [])
    products: dict[int, dict] = {}
    steps: list[dict] = []
    used: list[str] = []
    reminded = corrected = False

    for step in range(MAX_STEPS + 1):
        # The last round gets no tools, which forces an answer.
        message = llm(messages, SCHEMAS if step < MAX_STEPS else None)
        if not message.tool_calls:
            wrong = unsupported_amounts(message.content or "", messages) if used else []
            if wrong and not corrected and step < MAX_STEPS:
                corrected = True
                messages += [{"role": "assistant", "content": message.content},
                             {"role": "system", "content": WRONG_AMOUNTS.format(", ".join(wrong))}]
                continue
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
            name, arguments = call.function.name, call.function.arguments
            notify({"type": "tool_start", "tool": name, "arguments": arguments})
            result, rows = run_tool(name, arguments)
            notify({"type": "tool_end", "tool": name, "summary": describe(result)})
            products.update({row["index"]: row for row in rows})
            steps.append({"tool": name, "arguments": arguments})
            if "error" not in result:
                used.append(call.function.name)
            messages.append({"role": "tool", "tool_call_id": call.id, "content": json.dumps(result)})

    text = re.sub(r"<(think|tool_call)>.*?</\1>", "", message.content or "", flags=re.DOTALL).strip()
    if used and unsupported_amounts(text, messages):
        # Still wrong after one correction: show the cards without the unreliable prose.
        text = "Here is what I found. Please check the prices on the cards below." if products else text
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
