#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

UI_PORT="${1:-${UI_PORT:-8501}}"
API_PORT="${API_PORT:-8000}"

close_port() {
  local port="$1"
  local pids
  pids="$(lsof -ti tcp:"${port}" || true)"
  if [[ -n "${pids}" ]]; then
    echo "Closing processes on port ${port}: ${pids}"
    kill -9 ${pids} >/dev/null 2>&1 || true
  fi
}

clean_caches() {
  echo "Cleaning Python and Streamlit caches"
  find "$ROOT_DIR" -type d -name "__pycache__" -prune -exec rm -rf {} +
  find "$ROOT_DIR" -type f \( -name "*.pyc" -o -name "*.pyo" \) -delete
  rm -rf "$ROOT_DIR/.pytest_cache" "$ROOT_DIR/.streamlit/cache"
  rm -rf "${HOME}/.streamlit/cache"
}

ensure_env_file() {
  if [[ ! -f "$ROOT_DIR/.env" ]]; then
    cp "$ROOT_DIR/.env.example" "$ROOT_DIR/.env"
  fi
}

ensure_venv() {
  if [[ ! -d "$ROOT_DIR/venv" ]]; then
    echo "Creating virtual environment"
    python3 -m venv "$ROOT_DIR/venv"
  fi
  # shellcheck disable=SC1091
  source "$ROOT_DIR/venv/bin/activate"
  python -m pip install --upgrade pip >/dev/null
  python -m pip install -r "$ROOT_DIR/requirements.txt" >/dev/null
}

cleanup() {
  if [[ -n "${API_PID:-}" ]]; then
    kill "${API_PID}" >/dev/null 2>&1 || true
  fi
}

ensure_env_file
clean_caches
close_port "$UI_PORT"
close_port "$API_PORT"
ensure_venv

# shellcheck disable=SC1091
source "$ROOT_DIR/venv/bin/activate"
export PYTHONPATH="$ROOT_DIR"
export API_PORT="$API_PORT"
export UI_PORT="$UI_PORT"
export SACO_API_BASE_URL="${SACO_API_BASE_URL:-http://127.0.0.1:${API_PORT}}"

trap cleanup EXIT INT TERM

echo "Starting SACO API on port ${API_PORT}"
uvicorn src.main:app --host 127.0.0.1 --port "$API_PORT" &
API_PID=$!
sleep 3

echo "Starting Streamlit UI on http://127.0.0.1:${UI_PORT}"
streamlit run ui.py --server.address 127.0.0.1 --server.port "$UI_PORT"
