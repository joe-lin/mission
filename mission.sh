#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"
RUN_DIR="$ROOT_DIR/.mission"
PYTHON_BIN="${PYTHON_BIN:-}"
NPM_BIN="${NPM_BIN:-npm}"

# 优先使用显式指定的解释器；否则自动选择已安装 uvicorn 的解释器。
# 系统 python3 可能没有后端依赖，直接启动 main.py 会 ModuleNotFoundError。
if [[ -z "$PYTHON_BIN" ]]; then
  for candidate in python3 \
    /opt/miniconda3/envs/agentenv/bin/python \
    "$HOME/miniconda3/envs/agentenv/bin/python" \
    "$HOME/anaconda3/envs/agentenv/bin/python"; do
    if { command -v "$candidate" >/dev/null 2>&1 || [[ -x "$candidate" ]]; } &&
       "$candidate" -c 'import uvicorn' >/dev/null 2>&1; then
      PYTHON_BIN="$candidate"
      break
    fi
  done
fi
if [[ -z "$PYTHON_BIN" ]]; then
  echo "未找到已安装 uvicorn 的 Python；请用 PYTHON_BIN=/path/to/python 指定后重试"
  exit 1
fi

NAMES=(main worker dingtalk frontend)

mkdir -p "$RUN_DIR"

pid_file() { echo "$RUN_DIR/$1.pid"; }
log_file() { echo "$RUN_DIR/$1.log"; }

is_alive() {
  local pid="${1:-}"
  [[ "$pid" =~ ^[0-9]+$ ]] && kill -0 "$pid" 2>/dev/null
}

read_pid() {
  local f
  f="$(pid_file "$1")"
  [[ -f "$f" ]] || return 0
  tr -d '[:space:]' < "$f"
}

kill_tree() {
  local pid="$1" sig="$2" child
  [[ "$pid" =~ ^[0-9]+$ ]] || return 0
  for child in $(pgrep -P "$pid" 2>/dev/null || true); do
    kill_tree "$child" "$sig"
  done
  kill "-$sig" "$pid" 2>/dev/null || true
}

stop_one() {
  local name="$1" pid f i
  pid="$(read_pid "$name")"
  f="$(pid_file "$name")"
  if ! is_alive "$pid"; then
    rm -f "$f"
    echo "$name: stopped"
    return 0
  fi

  echo "$name: stopping pid=$pid"
  kill_tree "$pid" TERM
  for i in $(seq 1 30); do
    is_alive "$pid" || break
    sleep 0.1
  done
  if is_alive "$pid"; then
    echo "$name: force killing pid=$pid"
    kill_tree "$pid" KILL
  fi
  rm -f "$f"
  echo "$name: stopped"
}

start_one() {
  local name="$1" pid
  pid="$(read_pid "$name")"
  if is_alive "$pid"; then
    echo "$name: already running pid=$pid"
    return 0
  fi

  # 端口占用是服务启动失败最常见原因；先给出明确提示，避免记录无效 PID。
  if [[ "$name" == "main" ]] && lsof -nP -iTCP:8000 -sTCP:LISTEN >/dev/null 2>&1; then
    echo "main: port 8000 already in use; see 'lsof -nP -iTCP:8000 -sTCP:LISTEN'"
    return 1
  fi
  if [[ "$name" == "frontend" ]] && lsof -nP -iTCP:5173 -sTCP:LISTEN >/dev/null 2>&1; then
    echo "frontend: port 5173 already in use; see 'lsof -nP -iTCP:5173 -sTCP:LISTEN'"
    return 1
  fi

  case "$name" in
    main)
      MISSION_EXTERNAL_WORKERS=1 nohup "$PYTHON_BIN" app/main.py >> "$(log_file main)" 2>&1 &
      ;;
    worker)
      nohup "$PYTHON_BIN" -c '
import asyncio
from app.services import event_worker

async def _run():
    inbox = asyncio.create_task(event_worker.loop())
    scheduler = asyncio.create_task(event_worker.scheduler_loop())
    try:
        await asyncio.gather(inbox, scheduler)
    finally:
        for task in (inbox, scheduler):
            task.cancel()
        for task in (inbox, scheduler):
            try:
                await task
            except asyncio.CancelledError:
                pass

asyncio.run(_run())
' >> "$(log_file worker)" 2>&1 &
      ;;
    dingtalk)
      nohup "$PYTHON_BIN" -c '
import asyncio
from app.services import dingtalk_stream

async def _run():
    task = dingtalk_stream.start()
    if task is None:
        print("DingTalk Stream disabled or not configured; exiting", flush=True)
        return
    try:
        await task
    finally:
        await dingtalk_stream.stop(task)

asyncio.run(_run())
' >> "$(log_file dingtalk)" 2>&1 &
      ;;
    frontend)
      if ! command -v "$NPM_BIN" >/dev/null 2>&1; then
        echo "frontend: npm not found; set NPM_BIN=/path/to/npm and retry"
        return 1
      fi
      nohup bash -c "cd '$FRONTEND_DIR' && exec '$NPM_BIN' run dev -- --host 127.0.0.1" >> "$(log_file frontend)" 2>&1 &
      ;;
  esac

  pid=$!
  echo "$pid" > "$(pid_file "$name")"
  sleep 0.4
  if ! is_alive "$pid"; then
    rm -f "$(pid_file "$name")"
    if [[ "$name" == "dingtalk" ]]; then
      echo "$name: exited (disabled or not configured); see $(log_file "$name")"
      return 0
    fi
    echo "$name: failed to start; see $(log_file "$name")"
    return 1
  fi
  echo "$name: started pid=$pid"
}

status() {
  local name pid
  for name in "${NAMES[@]}"; do
    pid="$(read_pid "$name")"
    if is_alive "$pid"; then
      echo "$name: running pid=$pid log=$(log_file "$name")"
    else
      echo "$name: stopped"
    fi
  done
}

start_all() {
  echo "PYTHON_BIN=$PYTHON_BIN"
  echo "NPM_BIN=$NPM_BIN"
  cd "$BACKEND_DIR"
  for name in "${NAMES[@]}"; do
    start_one "$name"
  done
  sleep 1
  status
}

stop_all() {
  for name in "${NAMES[@]}"; do
    stop_one "$name"
  done
}

case "${1:-}" in
  start)
    start_all
    ;;
  stop)
    stop_all
    ;;
  restart)
    stop_all
    start_all
    ;;
  status)
    status
    ;;
  logs)
    tail -f "$RUN_DIR/main.log" "$RUN_DIR/worker.log" "$RUN_DIR/dingtalk.log" "$RUN_DIR/frontend.log"
    ;;
  *)
    echo "Usage: $0 {start|stop|restart|status|logs}"
    exit 1
    ;;
esac



# ./mission.sh start      # 启动 main.py / Event Worker / 钉钉 Stream / 前端 Vite
# ./mission.sh stop       # 停止这 4 个进程及其子进程
# ./mission.sh restart    # 重启
# ./mission.sh status     # 查看运行状态
# ./mission.sh logs       # 跟踪日志
