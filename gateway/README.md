# gateway: local LLM serving, gateway and router

A home-lab version of an enterprise AI gateway on the Mac Studio: two local model runtimes behind one API, plus a router that picks a model per request.

```
client ──► router (:8000, model "auto")   decides small vs large
              │
              ▼
         LiteLLM gateway (:4000)          one API, aliases, keys, logging
              │
     ┌────────┴────────┐
     ▼                 ▼
  Ollama (:11434)   MLX (:8080)
  small model       Qwen 27B (4-bit)
```

| Component | Port | Role |
|---|---|---|
| Ollama | 11434 | Serves small models (llama.cpp-based, uses the Mac's GPU via Metal) |
| MLX (`mlx_lm.server`) | 8080 | Serves the large model with Apple's MLX framework |
| LiteLLM | 4000 | Gateway: one OpenAI-compatible API, model aliases `small` / `large` |
| Router (`router.py`) | 8000 | Picks `small` or `large` when a client asks for model `auto` |

All ports listen on `127.0.0.1` only. From the laptop, reach them through SSH tunnels.

## Folder layout

```
gateway/
  README.md
  litellm.yaml          # gateway config: model aliases
  router.py             # routing endpoint
  launchd/
    com.jhourihane.ollama.plist
    com.jhourihane.mlx.plist
```

## 1. Model runtimes as services (launchd)

Ollama and MLX run as launchd **daemons**: they start at boot without a login and run as your user. (`brew services` installs **agents** that need a graphical login, which fails on a headless Mac over SSH.)

**Install (once):**

```bash
mkdir -p ~/Library/Logs/llm
brew services stop ollama 2>/dev/null          # avoid two Ollamas fighting over the port
cd ~/projects/power-mlops/gateway/launchd
for svc in ollama mlx; do
  sudo cp com.jhourihane.$svc.plist /Library/LaunchDaemons/
  sudo chown root:wheel /Library/LaunchDaemons/com.jhourihane.$svc.plist
  sudo chmod 644 /Library/LaunchDaemons/com.jhourihane.$svc.plist
  sudo launchctl bootstrap system /Library/LaunchDaemons/com.jhourihane.$svc.plist
done
```

**Everyday commands:**

```bash
sudo launchctl kickstart -k system/com.jhourihane.mlx       # restart
sudo launchctl print system/com.jhourihane.ollama | head    # status
sudo launchctl bootout system /Library/LaunchDaemons/com.jhourihane.mlx.plist   # stop and unload
```

Logs: `~/Library/Logs/llm/{ollama,mlx}.{log,err}`

**After editing a plist:** copy it to `/Library/LaunchDaemons/` again, then `bootout` and `bootstrap` it.

## 2. Verify the models are running

```bash
lsof -nP -iTCP -sTCP:LISTEN | grep -E ':8080|:11434'   # both ports listening?
curl -s localhost:11434/api/version                    # Ollama up?
curl -s localhost:8080/v1/models                       # MLX up, which model?
ollama ps                                              # Ollama models loaded in memory
```

The MLX server needs about a minute after start to load the 27B model.

**Quick test of each runtime:**

```bash
curl -s localhost:8080/v1/chat/completions -H "Content-Type: application/json" \
  -d '{"model":"mlx-community/Qwen3.8-27B-4bit","messages":[{"role":"user","content":"Say OK"}],"max_tokens":20}'

curl -s localhost:11434/api/generate \
  -d '{"model":"<small-model-name>","prompt":"Say OK","stream":false}'
```

## 3. Loading and managing models

**Ollama (small models):**

```bash
ollama list                    # installed models
ollama pull <model-name>       # download a model
ollama ps                      # models currently in memory
ollama stop <model-name>       # unload from memory
ollama rm <model-name>         # delete from disk
```

Ollama loads a model on first request and unloads it after a few idle minutes.

**MLX (large model):** the model is set in `launchd/com.jhourihane.mlx.plist` (`--model ...`). To switch models: edit the plist, reinstall it (section 1), and restart. The first start downloads the model from Hugging Face into `~/.cache/huggingface/`, which can take a while for large models.

**Memory:** the 27B model at 4-bit needs roughly 15\u201317 GB on its own. With a small model, the kind cluster and Jupyter running too, watch memory pressure in Activity Monitor; swapping makes latency measurements meaningless.

## 4. The gateway (LiteLLM)

`gateway/litellm.yaml`:

```yaml
model_list:
  - model_name: small
    litellm_params:
      model: ollama_chat/<small-model-name>
      api_base: http://localhost:11434
  - model_name: large
    litellm_params:
      model: openai/mlx-community/Qwen3.8-27B-4bit
      api_base: http://localhost:8080/v1
      api_key: none
```

```bash
uv run litellm --config gateway/litellm.yaml --port 4000
curl -s localhost:4000/v1/models        # should list: small, large
```

Later additions: virtual API keys per "team", budgets and rate limits, usage logging.

## 5. The router

`router.py` exposes an OpenAI-compatible endpoint. When a client asks for model `auto`, it applies a rule and forwards to the gateway:

- Numbers, percentages or finance calculation words (interest, ratio, income, tax, ...) \u2192 `large`
- Everything else (definitions, translations, short explanations) \u2192 `small`

Each response includes `x_routed_to` and `x_latency_s`.

```bash
uv run uvicorn gateway.router:app --port 8000

curl -s localhost:8000/v1/chat/completions -H "Content-Type: application/json" \
  -d '{"model":"auto","messages":[{"role":"user","content":"What is the current ratio if current assets are 500k and liabilities 400k?"}]}'
```

**Limits:** keyword rules are crude. Version 2: let the small model classify each question as simple or complex first (LLM-based routing), and compare both approaches.

## 6. Experiment: always large vs always small vs routed

Run the six finance questions (see `scripts/bench_llm.py`) through each strategy by setting the model to `large`, `small` or `auto`. Record per strategy:

- correct answers (out of 6)
- total latency and time to first token
- input and output tokens (from the `usage` field; includes hidden reasoning tokens)

Six questions is a home-lab sample, not a benchmark: report it as such.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Nothing on port 11434 | Ollama not running (or `brew services` failed on headless Mac) | Use the launchd daemon (section 1); check `ollama.err` |
| `Could not enable service ... gui/501` | `brew services` needs a graphical login | Use the launchd daemons instead |
| MLX port open but requests hang | Model still loading | Wait a minute; check `mlx.log` |
| Address already in use | Two copies running (tmux and daemon, or brew and daemon) | Kill the tmux session / `brew services stop ollama` |
| Very slow answers | Memory pressure, swapping | Unload unused models (`ollama stop`), stop other workloads |
| LiteLLM can't reach a model | Wrong model name or port in `litellm.yaml` | Compare with `ollama list` and `curl localhost:8080/v1/models` |

