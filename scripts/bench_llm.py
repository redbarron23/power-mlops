"""Compare local LLMs on finance questions: latency, tokens, answers."""
import json, time, urllib.request

ENDPOINTS = {  # name: (base_url, model)
    "mlx-qwen27b": ("http://localhost:8080/v1", "mlx-community/Qwen3.8-27B-4bit"),
    "ollama-small": ("http://localhost:11434/v1", "MODEL_NAME_HERE"),
}
QUESTIONS = [
    "A loan of EUR 10,000 at 5% annual interest, compounded annually. What is the balance after 3 years? Answer with the number only.",
    "Revenue EUR 2.4m, operating costs EUR 1.9m, interest EUR 0.1m, tax 30% on profit before tax. What is net income?",
    "Current assets EUR 500k, current liabilities EUR 400k. What is the current ratio?",
    "Explain the difference between HGB and IFRS in two sentences.",
    "Translate 'Gewinn- und Verlustrechnung' and 'Rueckstellungen' into English and French.",
    "A portfolio's 1-day 99% Value at Risk is EUR 1m. What does that mean in one sentence?",
]

def ask(base, model, question):
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": question}],
                       "stream": True}).encode()
    req = urllib.request.Request(f"{base}/chat/completions", body, {"Content-Type": "application/json"})
    start, first, text = time.perf_counter(), None, ""
    with urllib.request.urlopen(req, timeout=600) as resp:
        for line in resp:
            line = line.decode().strip()
            if not line.startswith("data:") or line.endswith("[DONE]"):
                continue
            delta = json.loads(line[5:])["choices"][0]["delta"]
            chunk = delta.get("content") or delta.get("reasoning_content") or ""
            if chunk and first is None:
                first = time.perf_counter()
            text += chunk
    end = time.perf_counter()
    return {"ttft_s": round(first - start, 2) if first else None,
            "total_s": round(end - start, 2), "answer": text.strip()}

results = []
for name, (base, model) in ENDPOINTS.items():
    for i, q in enumerate(QUESTIONS, 1):
        r = ask(base, model, q)
        r.update(model=name, question=i)
        results.append(r)
        print(name, i, r["ttft_s"], r["total_s"], r["answer"][:80].replace("\n", " "))

with open("bench_results.json", "w") as f:
    json.dump(results, f, indent=2, ensure_ascii=False)
