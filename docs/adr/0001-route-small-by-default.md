# 0001. Route to the small local model by default; large only when needed

- **Status:** Accepted
- **Date:** 2026-12
- **Stakeholders:** trading (analyst questions), platform (capacity), risk (answer quality)

## Context

The lab serves two local models through one LiteLLM gateway: `small` (qwen2.5:7b in Ollama) and `large`
(Qwen3.8-27B-4bit in MLX). Both run on one Mac Studio, so every large-model call blocks capacity for others.
Analysts should not have to pick a model; clients send `model: "auto"` to the router (`gateway/router.py`).

Measured on the same finance question (current ratio), from `llm/README.md`:

| | small | large |
|---|---|---|
| Answer | 1.25 (correct) | 1.25 (correct) |
| Latency | 1.5 s (repeat runs 1.5 to 5.7 s) | 9.3 s (18 to 19 s under load) |
| Output tokens | 100 | 216, about half hidden reasoning |
| Noticed "liabilities" was ambiguous | no | yes |

## Options considered

1. **Always large.** Best judgement, but about six times the latency and the most capacity per call.
2. **Always small.** Fast and cheap, but misses ambiguity and multi-step reasoning.
3. **Route per request (chosen).** Small by default; large when the question looks numeric or multi-step.
4. **LLM-based router** (a model classifies the question). More accurate routing, but adds a model call to every request.

## Decision

Route per request with a simple, transparent rule: questions with numbers or finance-calculation words
(`interest`, `ratio`, `income`, `balance`, `compound`, `tax`, `%`) go to `large`; everything else to `small`.
Every response carries `x_routed_to` and `x_latency_s`, so each routing decision is visible and auditable.

## Consequences

- Easy questions stay fast; capacity on the Studio goes where reasoning matters.
- The rule is cheap and explainable, but it misroutes: a hard question without keywords goes to `small`
  (see the VaR example in post idea #5), and some easy numeric questions pay for `large`.
- Cost today is latency and capacity, not money; once a cloud alias (Bedrock, M6) or a GPU alias (vLLM, M6)
  exists, the same rule decides real spend, so routing becomes a FinOps control.

## Evidence and revisit

Evidence: the measurements above; `scripts/bench_llm.py` compares always-small, always-large and auto on six questions.
Revisit when Langfuse tracing (backlog M5) shows **cost and quality per successful outcome** per strategy, or when
the misroute rate on the evaluation set exceeds 10%. Then consider an LLM-based router or a confidence-based fallback.
