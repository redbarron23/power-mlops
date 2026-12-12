"""Route each request to a small or large model, behind the LiteLLM gateway.

Run:  uv run --env-file .env uvicorn gateway.router:app --host 127.0.0.1 --port 8000
"""
import logging
import os
import re
import time
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

GATEWAY = os.environ.get("GATEWAY_URL", "http://localhost:4000/v1/chat/completions")
GATEWAY_KEY = os.environ.get("LITELLM_MASTER_KEY", "")
CALC = re.compile(r"\d|%|interest|ratio|income|balance|calculate|compound|tax", re.I)

log = logging.getLogger("uvicorn.error")


def route(question: str) -> str:
    """Rule-based: numeric or multi-step finance questions go to the large model."""
    return "large" if CALC.search(question) else "small"


def last_user_text(messages: list[dict]) -> str:
    """Text of the last message; handles plain strings and OpenAI content parts."""
    content = messages[-1].get("content") or "" if messages else ""
    if isinstance(content, list):
        content = " ".join(p.get("text", "") for p in content if isinstance(p, dict))
    return content


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not GATEWAY_KEY:
        log.warning("LITELLM_MASTER_KEY is not set: the gateway will reject requests (401)")
    # one shared connection pool instead of a new client per request
    app.state.client = httpx.AsyncClient(timeout=600)
    yield
    await app.state.client.aclose()


app = FastAPI(lifespan=lifespan)


@app.get("/health")
async def health():
    return {"status": "ok", "gateway": GATEWAY}


@app.post("/v1/chat/completions")
async def chat(req: Request):
    body = await req.json()
    if body.get("model", "auto") == "auto":
        body["model"] = route(last_user_text(body.get("messages", [])))
    body["stream"] = False  # the router measures whole responses; no streaming pass-through

    start = time.perf_counter()
    headers = {"Authorization": f"Bearer {GATEWAY_KEY}"} if GATEWAY_KEY else {}
    resp = await req.app.state.client.post(GATEWAY, json=body, headers=headers)
    latency = round(time.perf_counter() - start, 2)
    log.info("routed to %s in %.2fs (status %s)", body["model"], latency, resp.status_code)

    out = resp.json()
    out["x_routed_to"] = body["model"]
    out["x_latency_s"] = latency
    # pass the gateway's status through, so clients see errors as errors
    return JSONResponse(out, status_code=resp.status_code)
