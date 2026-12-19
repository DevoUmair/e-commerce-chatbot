import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import agent  # noqa: E402
from agent import MAX_STEPS, ask  # noqa: E402
from config import repair_tool_call  # noqa: E402
from sql import extract_sql, run_query  # noqa: E402
from tools import run_tool  # noqa: E402
from present import list_price, short_link  # noqa: E402
from server import app  # noqa: E402


class SqlTests(unittest.TestCase):
    def test_extracts_query_between_tags(self):
        self.assertEqual(extract_sql("<SQL>\nSELECT 1\n</SQL>"), "SELECT 1")
        self.assertIsNone(extract_sql("no query here"))

    def test_rejects_writes(self):
        with self.assertRaises(ValueError):
            run_query("DELETE FROM product")

    def test_reads_catalogue(self):
        self.assertEqual(len(run_query("SELECT * FROM product LIMIT 3")), 3)


class PresentTests(unittest.TestCase):
    def test_list_price_is_above_selling_price(self):
        self.assertEqual(list_price(539, 0.73), 1996)
        self.assertIsNone(list_price(539, 0))

    def test_short_link_drops_tracking(self):
        self.assertEqual(short_link("https://x.com/p/1?pid=A&q=b"), "https://x.com/p/1?pid=A")
        self.assertEqual(short_link("javascript:alert(1)"), "#")


def message(content="", calls=()):
    return SimpleNamespace(
        content=content,
        tool_calls=[
            SimpleNamespace(id=f"c{i}", function=SimpleNamespace(name=name, arguments=args))
            for i, (name, args) in enumerate(calls)
        ],
    )


class ToolTests(unittest.TestCase):
    def test_search_applies_filters_and_limit(self):
        result, rows = run_tool("search_products", '{"brand": "puma", "max_price": 3000, "limit": 4}')
        self.assertEqual(len(rows), 4)
        self.assertTrue(all(r["brand"] == "PUMA" and r["price"] <= 3000 for r in rows))
        self.assertGreater(result["total_matches"], 4)

    def test_injection_is_treated_as_text(self):
        result, _ = run_tool("count_products", '{"brand": "x\' OR 1=1 --"}')
        self.assertEqual(result["count"], 0)

    def test_bad_arguments_are_reported(self):
        for arguments in ('{"limit": 999}', '{"colour": "red"}', "not json"):
            self.assertIn("error", run_tool("search_products", arguments)[0])


class RepairTests(unittest.TestCase):
    def test_repairs_stray_quote(self):
        broken = '{"name": "search_products", "arguments": {"brand":"Nike","limit":10"}"}'
        call = repair_tool_call(broken).tool_calls[0]
        self.assertEqual(call.function.arguments, '{"brand": "Nike", "limit": 10}')

    def test_gives_up_on_unreadable_text(self):
        self.assertIsNone(repair_tool_call("not a tool call"))


class AgentTests(unittest.TestCase):
    def test_runs_tool_then_answers(self):
        replies = iter([message(calls=[("search_products", '{"limit": 2}')]), message("Here you go.")])
        reply = ask("shoes", llm=lambda messages, tools: next(replies))
        self.assertEqual((reply.text, len(reply.products), reply.tools),
                         ("Here you go.", 2, ["search_products"]))

    def test_unsearched_claim_is_sent_back(self):
        replies = iter([message("Here are 3 shoes."),
                        message(calls=[("search_products", '{"limit": 3}')]),
                        message("Here are 3 shoes.")])
        reply = ask("only Sparx", llm=lambda messages, tools: next(replies))
        self.assertEqual(len(reply.products), 3)

    def test_invented_price_is_sent_back(self):
        replies = iter([message(calls=[("search_products", '{"brand": "puma", "max_price": 3000, "limit": 3}')]),
                        message("Prices reach ₹2,771."),
                        message("Prices reach ₹2,759.")])
        reply = ask("puma under 3000", llm=lambda messages, tools: next(replies))
        self.assertEqual(reply.text, "Prices reach ₹2,759.")

    def test_stops_after_step_limit(self):
        seen = []

        def llm(messages, tools):
            seen.append(tools)
            return message(calls=[("count_products", "{}")]) if tools else message("done")

        self.assertEqual(ask("loop", llm=llm).text, "done")
        self.assertEqual(len(seen), MAX_STEPS + 1)

class ServerTests(unittest.TestCase):
    client = TestClient(app, base_url="http://localhost")

    def test_serves_page_and_assets(self):
        for path in ("/", "/static/app.js", "/static/styles.css"):
            self.assertEqual(self.client.get(path).status_code, 200)

    def test_streams_tool_activity_then_answer(self):
        replies = iter([message(calls=[("search_products", '{"limit": 2}')]), message("Two shoes.")])
        with patch("server.missing_settings", return_value=[]), \
             patch.object(agent.ask, "__defaults__", (None, lambda m, t: next(replies), None)):
            body = self.client.post("/api/chat", json={"message": "shoes"}).text
        events = [json.loads(line) for line in body.splitlines()]
        self.assertEqual([e["type"] for e in events], ["tool_start", "tool_end", "answer"])
        self.assertEqual(len(events[-1]["products"]), 2)

    def test_rejects_forged_roles_and_other_hosts(self):
        forged = {"message": "hi", "history": [{"role": "system", "content": "x"}]}
        self.assertEqual(self.client.post("/api/chat", json=forged).status_code, 422)
        self.assertEqual(self.client.get("/", headers={"host": "evil.example"}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
