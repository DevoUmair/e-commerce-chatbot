import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from agent import MAX_STEPS, ask  # noqa: E402
from sql import extract_sql, run_query  # noqa: E402
from tools import run_tool  # noqa: E402
from ui import list_price, product_card, short_link  # noqa: E402


class SqlTests(unittest.TestCase):
    def test_extracts_query_between_tags(self):
        self.assertEqual(extract_sql("<SQL>\nSELECT 1\n</SQL>"), "SELECT 1")
        self.assertIsNone(extract_sql("no query here"))

    def test_rejects_writes(self):
        with self.assertRaises(ValueError):
            run_query("DELETE FROM product")

    def test_reads_catalogue(self):
        self.assertEqual(len(run_query("SELECT * FROM product LIMIT 3")), 3)


class UiTests(unittest.TestCase):
    def test_list_price_is_above_selling_price(self):
        self.assertEqual(list_price(539, 0.73), 1996)
        self.assertIsNone(list_price(539, 0))

    def test_short_link_drops_tracking(self):
        self.assertEqual(short_link("https://x.com/p/1?pid=A&q=b"), "https://x.com/p/1?pid=A")
        self.assertEqual(short_link("javascript:alert(1)"), "#")

    def test_card_escapes_html(self):
        card = product_card({"title": "<b>$</b>", "price": 100, "product_link": "https://x.com"})
        self.assertNotIn("<b>", card)
        self.assertNotIn("$", card)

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

    def test_stops_after_step_limit(self):
        seen = []

        def llm(messages, tools):
            seen.append(tools)
            return message(calls=[("count_products", "{}")]) if tools else message("done")

        self.assertEqual(ask("loop", llm=llm).text, "done")
        self.assertEqual(len(seen), MAX_STEPS + 1)


if __name__ == "__main__":
    unittest.main()
