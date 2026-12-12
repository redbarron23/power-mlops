#!/usr/bin/env bash
# llmctl.sh: manage the local LLM services (Ollama, MLX) on the Mac Studio.
# Usage: ./gateway/llmctl.sh <command> [args]   (run ./gateway/llmctl.sh help)

set -u

OLLAMA_URL="http://localhost:11434"
MLX_URL="http://localhost:8080"
PLIST_DIR="/Library/LaunchDaemons"
LOG_DIR="$HOME/Library/Logs/llm"
OLLAMA_BIN="/opt/homebrew/bin/ollama"

label() { echo "com.jhourihane.$1"; }   # ollama | mlx

check_service() {
  case "$1" in
    ollama|mlx) ;;
    *) echo "Unknown service '$1' (use: ollama | mlx | all)"; exit 1 ;;
  esac
}

for_each() {   # run a function for one service or both
  local fn="$1" svc="${2:-all}"
  if [ "$svc" = "all" ]; then
    "$fn" ollama; "$fn" mlx
  else
    check_service "$svc"; "$fn" "$svc"
  fi
}

is_loaded() { sudo launchctl print "system/$(label "$1")" >/dev/null 2>&1; }

start_one() {
  if is_loaded "$1"; then
    echo "$1: already loaded, restarting"
    sudo launchctl kickstart -k "system/$(label "$1")"
  else
    echo "$1: starting"
    sudo launchctl bootstrap system "$PLIST_DIR/$(label "$1").plist"
  fi
}

stop_one() {
  if is_loaded "$1"; then
    echo "$1: stopping"
    sudo launchctl bootout "system/$(label "$1")"
  else
    echo "$1: not running"
  fi
}

restart_one() { echo "$1: restarting"; sudo launchctl kickstart -k "system/$(label "$1")"; }

status() {
  echo "== Ports"
  lsof -nP -iTCP -sTCP:LISTEN 2>/dev/null | grep -E ':8080|:11434' || echo "(nothing listening on 8080 or 11434)"
  echo
  echo "== Ollama ($OLLAMA_URL)"
  if curl -sf "$OLLAMA_URL/api/version" >/dev/null; then
    echo "up, version: $(curl -s "$OLLAMA_URL/api/version")"
    echo "loaded models:"; "$OLLAMA_BIN" ps
  else
    echo "DOWN"
  fi
  echo
  echo "== MLX ($MLX_URL)"
  if curl -sf "$MLX_URL/v1/models" >/dev/null; then
    echo "up, serving: $(curl -s "$MLX_URL/v1/models")"
  else
    echo "DOWN (or still loading the model; try: $0 wait)"
  fi
}

wait_mlx() {   # wait until the MLX server answers (large models take a while to load)
  echo -n "waiting for MLX"
  for _ in $(seq 1 60); do
    if curl -sf "$MLX_URL/v1/models" >/dev/null; then echo " ready"; return 0; fi
    echo -n "."; sleep 3
  done
  echo " timed out after 3 minutes; check: $0 logs mlx"; return 1
}

load_model() {   # load an Ollama model into memory and keep it there
  local model="${1:?usage: $0 load <ollama-model> [keep_alive, e.g. 30m]}" keep="${2:-30m}"
  echo "loading $model (keep_alive $keep)"
  curl -s "$OLLAMA_URL/api/generate" \
    -d "{\"model\":\"$model\",\"prompt\":\"\",\"keep_alive\":\"$keep\"}" >/dev/null \
    && "$OLLAMA_BIN" ps
}

unload_model() {
  local model="${1:?usage: $0 unload <ollama-model>}"
  echo "unloading $model"; "$OLLAMA_BIN" stop "$model" && "$OLLAMA_BIN" ps
}

models() {
  echo "== Ollama: installed"; "$OLLAMA_BIN" list
  echo; echo "== Ollama: in memory"; "$OLLAMA_BIN" ps
  echo; echo "== MLX: serving"; curl -s "$MLX_URL/v1/models" || echo "MLX down"
  echo
}

test_models() {
  local small="${1:-}"
  echo "== MLX test"
  curl -s "$MLX_URL/v1/chat/completions" -H "Content-Type: application/json" \
    -d '{"model":"mlx-community/Qwen3.8-27B-4bit","messages":[{"role":"user","content":"Say OK"}],"max_tokens":20}' \
    || echo "MLX test failed"
  echo; echo
  if [ -n "$small" ]; then
    echo "== Ollama test ($small)"
    curl -s "$OLLAMA_URL/api/generate" -d "{\"model\":\"$small\",\"prompt\":\"Say OK\",\"stream\":false}" \
      || echo "Ollama test failed"
    echo
  else
    echo "(pass an Ollama model name to test it too: $0 test <model>)"
  fi
}

logs() {
  local svc="${1:-all}"
  if [ "$svc" = "all" ]; then logs ollama; logs mlx; return; fi
  check_service "$svc"
  echo "== $svc errors (last 30 lines)"; tail -n 30 "$LOG_DIR/$svc.err" 2>/dev/null || echo "(no log yet)"
  echo
}

usage() {
  cat <<EOF
Usage: $0 <command> [args]

  status                    ports, versions, loaded models
  start   [ollama|mlx|all]  start service(s) (default: all)
  stop    [ollama|mlx|all]  stop service(s)
  restart [ollama|mlx|all]  restart service(s)
  wait                      wait until MLX has loaded its model
  load    <model> [30m]     load an Ollama model into memory (keep_alive)
  unload  <model>           unload an Ollama model from memory
  models                    list installed and loaded models
  test    [ollama-model]    send "Say OK" to MLX (and the Ollama model)
  logs    [ollama|mlx|all]  show recent error logs
EOF
}

case "${1:-help}" in
  status)          status ;;
  start)           for_each start_one "${2:-all}" ;;
  stop)            for_each stop_one "${2:-all}" ;;
  restart)         for_each restart_one "${2:-all}" ;;
  wait)            wait_mlx ;;
  load)            shift; load_model "$@" ;;
  unload)          shift; unload_model "$@" ;;
  models|list)     models ;;
  test)            shift; test_models "$@" ;;
  logs)            logs "${2:-all}" ;;
  help|-h|--help)  usage ;;
  *)               echo "Unknown command: $1"; echo; usage; exit 1 ;;
esac
