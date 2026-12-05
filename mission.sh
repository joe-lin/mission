#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
RUN_DIR="$ROOT_DIR/.mission"
PYTHON_BIN="${PYTHON_BIN:-python3}"

NAMES=(main worker dingtalk)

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

  case "$name" in
    main)
      MISSION_EXTERNAL_WORKERS=1 nohup "$PYTHON_BIN" app/main.py >> "$(log_file main)" 2>&1 &
      ;;
    worker)
      nohup "$PYTHON_BIN" -c 'import asyncio; from app.services import event_worker; asyncio.run(event_worker.loop())' >> "$(log_file worker)" 2>&1 &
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
  esac

  echo $! > "$(pid_file "$name")"
  echo "$name: started pid=$!"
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
    tail -f "$RUN_DIR/main.log" "$RUN_DIR/worker.log" "$RUN_DIR/dingtalk.log"
    ;;
  *)
    echo "Usage: $0 {start|stop|restart|status|logs}"
    exit 1
    ;;
esac



# ./mission.sh start      # 启动 main.py / Event Worker / 钉钉 Stream
# ./mission.sh stop       # 停止这 3 个进程及其子进程
# ./mission.sh restart    # 重启
# ./mission.sh status     # 查看运行状态
# ./mission.sh logs       # 跟踪日志
