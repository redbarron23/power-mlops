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
  llmctl.sh             # start/stop services, load/unload models, status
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

Shortcut for everything in sections 1–3: `./gateway/llmctl.sh` (run it without arguments for help).

```bash
./gateway/llmctl.sh status        # ports, versions, loaded models
./gateway/llmctl.sh models        # installed vs in memory
./gateway/llmctl.sh test qwen2.5:7b
```

The same checks by hand:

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
  -d '{"model":"qwen2.5:7b","prompt":"Say OK","stream":false}'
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

**Memory:** the 27B model at 4-bit needs roughly 15–17 GB on its own. With a small model, the kind cluster and Jupyter running too, watch memory pressure in Activity Monitor; swapping makes latency measurements meaningless.

## 4. The gateway (LiteLLM)

`gateway/litellm.yaml`:

```yaml
model_list:
  - model_name: small
    litellm_params:
      model: ollama_chat/qwen2.5:7b
      api_base: http://localhost:11434
  - model_name: large
    litellm_params:
      model: openai/mlx-community/Qwen3.8-27B-4bit
      api_base: http://localhost:8080/v1
      api_key: none

general_settings:
  master_key: os.environ/LITELLM_MASTER_KEY
```

**Master key.** The proxy will not start without one. It lives in `.env` in the repo root, which is in `.gitignore` and never committed:

```bash
echo "LITELLM_MASTER_KEY=sk-local-$(openssl rand -hex 16)" >> .env
```

**Start** (in tmux). `--host 127.0.0.1` matters: LiteLLM's default is `0.0.0.0`, which exposes the gateway to the whole home network.

```bash
uv run --env-file .env litellm --config gateway/litellm.yaml --host 127.0.0.1 --port 4000

source .env
curl -s localhost:4000/v1/models -H "Authorization: Bearer $LITELLM_MASTER_KEY"   # small, large
curl -s localhost:4000/health   -H "Authorization: Bearer $LITELLM_MASTER_KEY"   # pings each backend
```

`/v1/models` only lists the aliases in the config; `/health` actually calls each backend, so it catches a wrong model name.

Later additions: virtual API keys per "team", budgets and rate limits, usage logging.

## 5. The router

`router.py` exposes an OpenAI-compatible endpoint. When a client asks for model `auto`, it applies a rule and forwards to the gateway:

- Numbers, percentages or finance calculation words (interest, ratio, income, tax, ...) → `large`
- Everything else (definitions, translations, short explanations) → `small`

Each response includes `x_routed_to` and `x_latency_s`. The router reads `LITELLM_MASTER_KEY` and sends it to the gateway, so clients of the router need no key. Gateway errors are passed through with their status code.

```bash
uv run --env-file .env uvicorn gateway.router:app --host 127.0.0.1 --port 8000
curl -s localhost:8000/health

curl -s localhost:8000/v1/chat/completions -H "Content-Type: application/json" \
  -d '{"model":"auto","messages":[{"role":"user","content":"What is the current ratio if current assets are 500k and liabilities 400k?"}]}'
```

**Limits:** keyword rules are crude. Version 2: let the small model classify each question as simple or complex first (LLM-based routing), and compare both approaches.

## 6. Experiment: always large vs always small vs routed

`scripts/bench_llm.py` sends six finance questions through the router once per strategy (`small`, `large`, `auto`) and records, per answer:

- which model answered (`routed_to`)
- total latency
- prompt and completion tokens (completion includes hidden reasoning tokens)
- correctness: checked automatically for the three numeric questions; judge the three text answers by hand in the JSON

```bash
uv run python scripts/bench_llm.py               # all three strategies
uv run python scripts/bench_llm.py small auto    # a subset
```

Output: a summary table on screen and `results/bench_<timestamp>.json`. Commit the run you quote in a post, so the numbers can be checked.

Load the small model first (`./gateway/llmctl.sh load qwen2.5:7b 30m`) so the first question doesn't include loading time. The router doesn't stream, so time to first token isn't measured here.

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
| `model '...' not found` from Ollama | Placeholder or typo in `litellm.yaml` | Fix the name, restart LiteLLM (it reads the config only at startup) |
| LiteLLM won't start, asks for a key | No master key | Create `.env` (section 4), start with `--env-file .env` |
| `401` from the router | Router started without `.env` | Restart it with `uv run --env-file .env ...` |
| LiteLLM log says `0.0.0.0:4000` | Default host | Add `--host 127.0.0.1` |

