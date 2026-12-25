#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
PORT=5054
BASE_URL="http://127.0.0.1:${PORT}"
HEALTH_URL="${BASE_URL}/api/health"
LOG_FILE="$BACKEND_DIR/server.log"

MODE="auto"
FORCE_RESTART=0

for arg in "$@"; do
  case "$arg" in
    --web) MODE="web" ;;
    --electron) MODE="electron" ;;
    --restart) FORCE_RESTART=1 ;;
    -h|--help)
      echo "用法: bash ./start.sh [--web | --electron] [--restart]"
      echo "  (无参数)    自动拉起 Python 后端并启动 Electron 桌面端（若未安装 Electron 则自动打开浏览器）"
      echo "  --web      自动拉起 Python 后端并在系统浏览器中打开"
      echo "  --electron 仅使用 Electron 桌面端启动"
      echo "  --restart  先重启占用 5054 端口的旧后端进程，再启动前后端"
      exit 0
      ;;
  esac
done

resolve_python() {
  if [ -n "${PYTHON_BIN:-}" ] && [ -x "$PYTHON_BIN" ]; then
    echo "$PYTHON_BIN"
    return
  fi
  for candidate in \
    "$BACKEND_DIR/.venv/bin/python3" \
    "/usr/local/bin/python3" \
    "/opt/homebrew/bin/python3" \
    "/Library/Frameworks/Python.framework/Versions/3.12/bin/python3" \
    "/Library/Frameworks/Python.framework/Versions/3.11/bin/python3" \
    "$(command -v python3 2>/dev/null || true)"; do
    if [ -n "$candidate" ] && [ -x "$candidate" ]; then
      echo "$candidate"
      return
    fi
  done
  return 1
}

check_health() {
  curl -fsS --max-time 1 "$HEALTH_URL" >/dev/null 2>&1
}

PY_PID=""
cleanup() {
  if [ -n "$PY_PID" ] && kill -0 "$PY_PID" 2>/dev/null; then
    echo ""
    echo "🛑 正在关闭团团笔记后端 (PID: $PY_PID)..."
    kill "$PY_PID" 2>/dev/null || true
    wait "$PY_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

if [ "$FORCE_RESTART" -eq 1 ]; then
  EXISTING_PIDS="$(lsof -ti tcp:${PORT} 2>/dev/null || true)"
  if [ -n "$EXISTING_PIDS" ]; then
    echo "🔄 正在停止占用端口 ${PORT} 的旧后端进程..."
    kill $EXISTING_PIDS 2>/dev/null || true
    sleep 1
  fi
fi

if [ ! -f "$ROOT_DIR/frontend/dist/index.html" ] && command -v npm >/dev/null 2>&1; then
  echo "📦 首次运行，正在构建 React 前端..."
  (cd "$ROOT_DIR" && npm run build:web)
fi

if check_health; then
  echo "✅ 检测到团团笔记后端已在 ${BASE_URL} 运行，直接复用。"
else
  PYTHON_EXE="$(resolve_python || true)"
  if [ -z "$PYTHON_EXE" ]; then
    echo "❌ 未找到 python3，请先安装 Python 3.10+ 并执行：pip3 install -r backend/requirements.txt"
    exit 1
  fi

  echo "🚀 正在启动 Python 后端 (${PYTHON_EXE})..."
  (
    cd "$BACKEND_DIR"
    PYTHONUNBUFFERED=1 "$PYTHON_EXE" app.py >"$LOG_FILE" 2>&1
  ) &
  PY_PID=$!

  READY=0
  for _ in $(seq 1 60); do
    if check_health; then
      READY=1
      break
    fi
    if ! kill -0 "$PY_PID" 2>/dev/null; then
      echo "❌ Python 后端提前退出，最近日志如下："
      tail -n 25 "$LOG_FILE" 2>/dev/null || true
      exit 1
    fi
    sleep 0.3
  done

  if [ "$READY" -ne 1 ]; then
    echo "❌ 等待后端就绪超时 (${HEALTH_URL})，最近日志如下："
    tail -n 25 "$LOG_FILE" 2>/dev/null || true
    exit 1
  fi
  echo "✅ Python 后端已就绪：${BASE_URL} (PID: $PY_PID)"
fi

HAS_ELECTRON=0
if [ -f "$ROOT_DIR/node_modules/electron/path.txt" ] && command -v npm >/dev/null 2>&1; then
  HAS_ELECTRON=1
fi

if [ "$MODE" = "electron" ] || { [ "$MODE" = "auto" ] && [ "$HAS_ELECTRON" -eq 1 ]; }; then
  if [ "$HAS_ELECTRON" -ne 1 ]; then
    echo "❌ 未检测到可用的 Electron，请先在 02-complete 目录安装依赖，或改用 bash ./start.sh --web"
    exit 1
  fi
  echo "🖥️  正在启动团团笔记桌面端 (Electron)..."
  cd "$ROOT_DIR"
  npm start
else
  echo "🌐 正在打开浏览器：${BASE_URL}"
  if command -v open >/dev/null 2>&1; then
    open "$BASE_URL"
  elif command -v xdg-open >/dev/null 2>&1; then
    xdg-open "$BASE_URL"
  fi
  if [ -n "$PY_PID" ]; then
    echo "✨ 前后端已运行（按 Ctrl+C 停止服务）"
    wait "$PY_PID"
  fi
fi
