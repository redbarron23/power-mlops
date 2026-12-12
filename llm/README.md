# llm: testing the LLM router

Side experiments with the local LLM gateway and router (see [`gateway/README.md`](../gateway/README.md) for how they are set up). Not part of the electricity price forecasting pipeline; these test how a small and a large local model compare, and whether routing between them is worth it.

## Setup (Mac Studio)

| Alias | Model | Runtime |
|---|---|---|
| `small` | Qwen2.5 7B | Ollama |
| `large` | Qwen 27B (4-bit) | Apple MLX (`mlx_lm.server`) |

Requests go to the router on `:8000`, which forwards to the LiteLLM gateway on `:4000`. Clients only see the aliases `small`, `large` or `auto` (router picks), never the runtime behind them.

## Test 1: current ratio

Ask the same question of each model by changing `"model"`:

```bash
curl -s localhost:8000/v1/chat/completions -H "Content-Type: application/json" \
  -d '{"model":"large","messages":[{"role":"user","content":"What is the current ratio if current assets are 500k and liabilities 400k?"}]}' \
  | python3 -m json.tool
```

To save a response for the repo:

```bash
for m in small large; do
  curl -s localhost:8000/v1/chat/completions -H "Content-Type: application/json" \
    -d "{\"model\":\"$m\",\"messages\":[{\"role\":\"user\",\"content\":\"What is the current ratio if current assets are 500k and liabilities 400k?\"}]}" \
    | python3 -m json.tool > llm/responses/current_ratio_$m.json
done
```

### Results

| | Small (Qwen2.5 7B) | Large (Qwen 27B, 4-bit) |
|---|---|---|
| Answer | 1.25 | 1.25:1, and flags that the ratio can't be calculated if 400k is total liabilities |
| Latency | 1.5 s | 9.3 s |
| Output tokens | 100 | 216 (about half hidden reasoning) |

The question says "liabilities", not "current liabilities". The small model assumed they were current liabilities. The large model noticed the ambiguity, visible in its `reasoning_content`:

> Ambiguity: current ratio uses current liabilities, not total liabilities.

Both gave the right number; only the large model pointed out the missing information.

Full responses: [`responses/current_ratio_small.json`](responses/current_ratio_small.json), [`responses/current_ratio_large.json`](responses/current_ratio_large.json)

Run-to-run variation: the small model's answer length and latency vary (repeat runs: 1.5 to 5.7 s, 119 to 184 tokens; the saved file is a 4.7 s, 136-token run). The large model's answer is the same every time (216 tokens), but its latency rose from 9.3 s to about 18 to 19 s when the Studio was under more load.

Useful fields in the response:

- `choices[0].message.content`: the answer
- `choices[0].message.reasoning_content`: the model's hidden reasoning (counted in `completion_tokens`)
- `usage`: prompt and completion tokens
- `x_routed_to`, `x_latency_s`: added by the router

### Takeaways

1. On easy questions a bigger model doesn't buy accuracy; it buys judgement, here at about six times the latency.
2. That is the case for routing: send each question to the cheapest model that's good enough. The hard part is knowing in advance which questions need judgement.
3. The gateway makes swapping models a config change, since clients only use aliases.

One question is an anecdote, not a benchmark.

## Next

Six finance questions (`scripts/bench_llm.py`), three strategies (always `small`, always `large`, `auto`), measuring latency, tokens and accuracy.
