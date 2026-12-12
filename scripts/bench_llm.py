"""Compare routing strategies on finance questions: always small, always large, routed (auto).

All requests go through the router (:8000), which forwards to the LiteLLM gateway (:4000).
Strategies are just model names: "small" and "large" pass through, "auto" is routed.

Run (router and gateway must be up):
    uv run python scripts/bench_llm.py                 # all three strategies
    uv run python scripts/bench_llm.py small auto      # a subset

Results go to results/bench_<timestamp>.json, plus a summary table on screen.
"""
import json
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

ROUTER = "http://localhost:8000/v1/chat/completions"
RESULTS = Path(__file__).resolve().parent.parent / "results"

# (question, expected number or None). Numeric answers are checked automatically;
# the free-text answers (None) are judged by hand from the JSON file.
QUESTIONS = [
    ("A loan of EUR 10,000 at 5% annual interest, compounded annually. "
     "What is the balance after 3 years? Answer with the number only.", 11576.25),
    ("Revenue EUR 2.4m, operating costs EUR 1.9m, interest EUR 0.1m, tax 30% on profit "
     "before tax. What is net income in EUR?", 280000),
    ("Current assets EUR 500k, current liabilities EUR 400k. What is the current ratio?", 1.25),
    ("Explain the difference between HGB and IFRS in two sentences.", None),
    ("Translate 'Gewinn- und Verlustrechnung' and 'Rueckstellungen' into English and French.", None),
    ("A portfolio's 1-day 99% Value at Risk is EUR 1m. What does that mean in one sentence?", None),
]


def numbers_in(text: str) -> list[float]:
    """All numbers in a text, accepting 11,576.25 / 11576.25 / 280k / 0.28m."""
    found = []
    for m in re.finditer(r"(\d[\d,]*\.?\d*)\s*(k|m|million)?\b", text, re.I):
        value = float(m.group(1).replace(",", ""))
        unit = (m.group(2) or "").lower()
        found.append(value * (1_000 if unit == "k" else 1_000_000 if unit in ("m", "million") else 1))
    return found


def is_correct(answer: str, expected: float | None) -> bool | None:
    if expected is None:
        return None
    return any(abs(n - expected) <= max(0.01, abs(expected) * 0.001) for n in numbers_in(answer))


def ask(model: str, question: str) -> dict:
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": question}]}).encode()
    req = urllib.request.Request(ROUTER, body, {"Content-Type": "application/json"})
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=600) as resp:
            out = json.load(resp)
    except urllib.error.HTTPError as e:
        return {"error": f"HTTP {e.code}: {e.read().decode()[:200]}",
                "total_s": round(time.perf_counter() - start, 2)}
    usage = out.get("usage") or {}
    details = usage.get("completion_tokens_details") or {}
    return {
        "routed_to": out.get("x_routed_to"),
        "total_s": round(time.perf_counter() - start, 2),
        "prompt_tokens": usage.get("prompt_tokens"),
        "completion_tokens": usage.get("completion_tokens"),  # includes hidden reasoning tokens
        "reasoning_tokens": details.get("reasoning_tokens"),
        "answer": (out["choices"][0]["message"].get("content") or "").strip(),
    }


def summarise(results: list[dict], strategies: list[str]) -> None:
    print(f"\n{'strategy':<8} {'correct':>8} {'total s':>8} {'out tok':>8}  routed to")
    for s in strategies:
        rows = [r for r in results if r["strategy"] == s and "error" not in r]
        checked = [r["correct"] for r in rows if r["correct"] is not None]
        routes = {}
        for r in rows:
            routes[r["routed_to"]] = routes.get(r["routed_to"], 0) + 1
        print(f"{s:<8} {sum(checked):>4}/{len(checked):<3} "
              f"{sum(r['total_s'] for r in rows):>8.1f} "
              f"{sum(r['completion_tokens'] or 0 for r in rows):>8}  {routes}")
    errors = [r for r in results if "error" in r]
    if errors:
        print(f"\n{len(errors)} request(s) failed, e.g. {errors[0]['error']}")


def main(strategies: list[str]) -> None:
    results = []
    for strategy in strategies:
        for i, (question, expected) in enumerate(QUESTIONS, 1):
            r = ask(strategy, question)
            r.update(strategy=strategy, question=i,
                     correct=is_correct(r.get("answer", ""), expected) if "error" not in r else None)
            results.append(r)
            shown = r.get("error") or r["answer"][:70].replace("\n", " ")
            print(f"{strategy:<6} Q{i} -> {r.get('routed_to', '?'):<6} {r['total_s']:>6.1f}s  {shown}")

    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"bench_{datetime.now():%Y%m%d-%H%M}.json"
    out.write_text(json.dumps(results, indent=2, ensure_ascii=False))
    summarise(results, strategies)
    print(f"\nSaved {out}")


if __name__ == "__main__":
    main(sys.argv[1:] or ["small", "large", "auto"])
