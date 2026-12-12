"""Route each request to a small or large model, behind the LiteLLM gateway."""
import re, time
import httpx
from fastapi import FastAPI, Request

GATEWAY = "http://localhost:4000/v1/chat/completions"
CALC = re.compile(r"\d|%|interest|ratio|income|balance|calculate|compound|tax", re.I)

def route(question: str) -> str:
    """Rule-based: numeric or multi-step finance questions go to the large model."""
    return "large" if CALC.search(question) else "small"

app = FastAPI()

@app.post("/v1/chat/completions")
async def chat(req: Request):
    body = await req.json()
    question = body["messages"][-1]["content"]
    if body.get("model", "auto") == "auto":
        body["model"] = route(question)
    body["stream"] = False
    start = time.perf_counter()
    async with httpx.AsyncClient(timeout=600) as client:
        resp = await client.post(GATEWAY, json=body)
    out = resp.json()
    out["x_routed_to"] = body["model"]
    out["x_latency_s"] = round(time.perf_counter() - start, 2)
    return out
