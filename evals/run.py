"""Score a bot on the golden set.

python evals/run.py --bot router      the original fixed-route bot
python evals/run.py --bot agent       the tool-calling agent

Results are saved after every case. If a Groq daily limit stops the run, run the
same command later and it continues where it left off (--fresh starts over).
"""
import argparse
import json
import os
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "app"))
sys.path.insert(0, str(HERE))

from groq import RateLimitError  # noqa: E402

from config import DB_PATH  # noqa: E402
from faq import get_collection  # noqa: E402
from metrics import has_fact, matching_rows, products_correct, retrieval_scores  # noqa: E402


def load_bot(name: str):
    if name == "agent":
        from agent import ask

        return ask
    from chatbot import ask

    return lambda question, history: ask(question)


def run_case(ask, case: dict) -> dict:
    history = []
    for turn in case["turns"]:
        start = time.perf_counter()
        reply = ask(turn, history)
        seconds = time.perf_counter() - start
        history += [{"role": "user", "content": turn},
                    {"role": "assistant", "content": reply.text, "products": reply.products}]

    checks = {"tools": set(reply.tools) == set(case["tools"])}
    if case.get("count"):
        total = len(matching_rows(DB_PATH, case["filters"]))
        checks["result"] = str(total) in reply.text.replace(",", "")
    elif "filters" in case:
        checks["result"] = products_correct(DB_PATH, case["filters"], reply.products)
    if "facts" in case:
        checks["facts"] = has_fact(reply.text, case["facts"])
    if case["category"] == "out_of_scope":
        checks["declined"] = not reply.tools and not reply.products
    return {"id": case["id"], "category": case["category"], "passed": all(checks.values()),
            "checks": checks, "seconds": round(seconds, 2), "answer": reply.text,
            "steps": reply.steps}


def retrieval(cases: list[dict]) -> dict:
    scores = []
    for case in cases:
        if case["category"] != "policy":
            continue
        found = get_collection().query(query_texts=[case["turns"][-1]], n_results=5)
        ranked = [int(i.split("_")[1]) for i in found["ids"][0]]
        scores.append(retrieval_scores(ranked, case["faq_ids"]))
    return {"recall@5": round(statistics.mean(s[0] for s in scores), 3),
            "mrr": round(statistics.mean(s[1] for s in scores), 3)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bot", choices=["router", "agent"], default="agent")
    parser.add_argument("--only", help="run one category")
    parser.add_argument("--model", default="openai/gpt-oss-20b", help="keep the same for bots you compare")
    parser.add_argument("--fresh", action="store_true", help="ignore saved results")
    parser.add_argument("--pause", type=float, default=2.0, help="seconds between cases, for rate limits")
    args = parser.parse_args()

    cases = [json.loads(line) for line in (HERE / "golden_set.jsonl").read_text("utf-8").splitlines()]
    cases = [c for c in cases if not args.only or c["category"] == args.only]
    os.environ["GROQ_MODEL"] = args.model
    suffix = f"-{args.only}" if args.only else ""
    out = HERE / "results" / f"{args.bot}{suffix}.json"
    done = {}
    if out.exists() and not args.fresh:
        saved = json.loads(out.read_text("utf-8"))
        if saved["summary"].get("model") == args.model:
            done = {r["id"]: r for r in saved["results"] if "error" not in r}

    ask = load_bot(args.bot)
    for case in cases:
        if case["id"] in done:
            continue
        try:
            result = run_case(ask, case)
        except RateLimitError as error:
            print(f"Stopped at {case['id']}, Groq rate limit: {error}")
            break
        except Exception as error:
            result = {"id": case["id"], "category": case["category"], "passed": False,
                      "error": f"{type(error).__name__}: {error}"[:300]}
        done[case["id"]] = result
        print(("PASS" if result["passed"] else "FAIL"), result["id"], flush=True)
        results = list(done.values())
        out.write_text(json.dumps({"summary": {"model": args.model}, "results": results}, indent=1), "utf-8")
        time.sleep(args.pause)
    results = list(done.values())

    groups = defaultdict(list)
    for result in results:
        groups[result["category"]].append(result["passed"])
    summary = {"model": args.model}
    summary.update({name: f"{sum(v)}/{len(v)}" for name, v in groups.items()})
    summary["total"] = f"{sum(r['passed'] for r in results)}/{len(results)} (of {len(cases)} cases)"
    tool_checks = [r["checks"]["tools"] for r in results if "checks" in r]
    if tool_checks:
        summary["tool_accuracy"] = round(sum(tool_checks) / len(tool_checks), 3)
    times = sorted(r["seconds"] for r in results if "seconds" in r)
    if times:
        summary["median_seconds"] = statistics.median(times)
        summary["p95_seconds"] = times[int(0.95 * (len(times) - 1))]
    summary.update(retrieval(cases) if any(c["category"] == "policy" for c in cases) else {})

    out.write_text(json.dumps({"summary": summary, "results": results}, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
