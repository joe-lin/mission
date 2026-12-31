#!/usr/bin/env bash
set -euo pipefail

# 解析脚本真实路径：跟随符号链接（如把 mission.sh 链到 ~/bin 调用），
# 保证 ROOT_DIR 始终指向仓库根而非链接所在目录。
SOURCE="${BASH_SOURCE[0]}"
while [[ -L "$SOURCE" ]]; do
  _link_dir="$(cd -P "$(dirname "$SOURCE")" && pwd)"
  SOURCE="$(readlink "$SOURCE")"
  [[ "$SOURCE" != /* ]] && SOURCE="$_link_dir/$SOURCE"
done
ROOT_DIR="$(cd -P "$(dirname "$SOURCE")" && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"
RUN_DIR="$ROOT_DIR/.mission"
PYTHON_BIN="${PYTHON_BIN:-}"
NODE_BIN="${NODE_BIN:-}"
NPM_BIN="${NPM_BIN:-npm}"
# 后端端口：与 backend/app/main.py 的 uvicorn.run(port=...) 保持一致。
MISSION_PORT="${MISSION_PORT:-8003}"
FRONTEND_PORT="${FRONTEND_PORT:-5173}"

# 优先使用显式指定的解释器；否则自动选择已安装 uvicorn 的解释器。
# 不认固定环境名/安装路径，只认「能否 import uvicorn」：
# 依次尝试 PATH 上的 python3、仓库/后端 venv、常见 conda/mamba 安装布局下的任意环境。
if [[ -z "$PYTHON_BIN" ]]; then
  for candidate in \
    "$(command -v python3 2>/dev/null || true)" \
    "$ROOT_DIR/.venv/bin/python" \
    "$BACKEND_DIR/.venv/bin/python" \
    /opt/miniconda3/envs/*/bin/python \
    /opt/miniforge3/envs/*/bin/python \
    "$HOME"/miniconda3/envs/*/bin/python \
    "$HOME"/miniforge3/envs/*/bin/python \
    "$HOME"/miniconda/envs/*/bin/python \
    "$HOME"/anaconda3/envs/*/bin/python \
    "$HOME"/mambaforge/envs/*/bin/python; do
    if [[ -n "$candidate" && -x "$candidate" ]] &&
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

port_listener() {
  local port="$1"
  # set -o pipefail 下端口空闲时 lsof 返回 1 会让整个脚本提前退出，
  # 用 `|| true` 吞掉该状态，让调用方拿到空字符串继续走启动流程。
  { lsof -nP -iTCP:"$port" -sTCP:LISTEN 2>/dev/null || true; } | awk 'NR==2 {print $2}'
}

node_supported() {
  local bin="$1" version major minor
  [[ -x "$bin" ]] || return 1
  version="$("$bin" -p 'process.versions.node' 2>/dev/null)" || return 1
  IFS=. read -r major minor _ <<< "$version"
  [[ "$major" =~ ^[0-9]+$ && "$minor" =~ ^[0-9]+$ ]] || return 1
  if (( major > 22 )); then return 0; fi
  if (( major == 22 && minor >= 12 )); then return 0; fi
  if (( major == 20 && minor >= 19 )); then return 0; fi
  return 1
}

resolve_node() {
  local nvmrc candidate
  nvmrc="$(tr -d '[:space:]' < "$FRONTEND_DIR/.nvmrc" 2>/dev/null || true)"
  # PATH 上的 node（含 Homebrew/系统包管理器链接）、.nvmrc 指定版本、nvm 已装版本。
  for candidate in \
    "${NODE_BIN:-}" \
    "$(command -v node 2>/dev/null || true)" \
    "$HOME/.nvm/versions/node/v${nvmrc}/bin/node" \
    "$HOME"/.nvm/versions/node/*/bin/node; do
    if node_supported "$candidate"; then
      NODE_BIN="$candidate"
      return 0
    fi
  done
  NODE_BIN=""
  return 1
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
  local name="$1" pid port listener
  pid="$(read_pid "$name")"
  if is_alive "$pid"; then
    echo "$name: already running pid=$pid"
    return 0
  fi

  # 按实际端口检测占用；端口被外部进程占用时不再记录无效 PID。
  if [[ "$name" == "main" ]]; then
    listener="$(port_listener "$MISSION_PORT")"
    if [[ -n "$listener" ]]; then
      echo "main: port $MISSION_PORT already in use by pid=$listener; see 'lsof -nP -iTCP:$MISSION_PORT -sTCP:LISTEN'"
      return 1
    fi
  fi
  if [[ "$name" == "frontend" ]]; then
    listener="$(port_listener "$FRONTEND_PORT")"
    if [[ -n "$listener" ]]; then
      echo "frontend: port $FRONTEND_PORT already in use by pid=$listener; see 'lsof -nP -iTCP:$FRONTEND_PORT -sTCP:LISTEN'"
      return 1
    fi
  fi

  case "$name" in
    main)
      # 端口从环境变量传给 main.py，避免脚本与代码两处硬编码不一致。
      MISSION_EXTERNAL_WORKERS=1 MISSION_PORT="$MISSION_PORT" \
        nohup "$PYTHON_BIN" app/main.py >> "$(log_file main)" 2>&1 &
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
      if [[ -z "$NODE_BIN" ]]; then
        echo "frontend: 未找到满足 Vite 8 的 Node（需 ^20.19 或 >=22.12）；请用 NODE_BIN=/path/to/node 指定"
        return 1
      fi
      if ! command -v "$NPM_BIN" >/dev/null 2>&1; then
        echo "frontend: npm not found; set NPM_BIN=/path/to/npm and retry"
        return 1
      fi
      PATH="$(dirname "$NODE_BIN"):$PATH" nohup bash -c "cd '$FRONTEND_DIR' && exec '$NPM_BIN' run dev -- --host 127.0.0.1" >> "$(log_file frontend)" 2>&1 &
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

  # 进程活着不代表服务真的起来：对有 TCP 端口的服务校验监听已建立。
  if [[ "$name" == "main" || "$name" == "frontend" ]]; then
    if [[ "$name" == "main" ]]; then port="$MISSION_PORT"; else port="$FRONTEND_PORT"; fi
    for _ in $(seq 1 30); do
      listener="$(port_listener "$port")"
      [[ -n "$listener" ]] && break
      sleep 0.2
    done
    if [[ -z "$(port_listener "$port")" ]]; then
      echo "$name: pid=$pid alive but port $port not listening; see $(log_file "$name")"
      return 1
    fi
  fi

  echo "$name: started pid=$pid"
}

status_one() {
  local name="$1" pid listener
  pid="$(read_pid "$name")"
  if is_alive "$pid"; then
    local extra=""
    if [[ "$name" == "main" ]]; then
      listener="$(port_listener "$MISSION_PORT")"
      [[ -n "$listener" ]] && extra=" (port $MISSION_PORT listener pid=$listener)"
    elif [[ "$name" == "frontend" ]]; then
      listener="$(port_listener "$FRONTEND_PORT")"
      [[ -n "$listener" ]] && extra=" (port $FRONTEND_PORT listener pid=$listener)"
    fi
    echo "$name: running pid=$pid log=$(log_file "$name")$extra"
  else
    echo "$name: stopped"
  fi
}

status() {
  local n
  for n in "${NAMES[@]}"; do
    status_one "$n"
  done
}

resolve_targets() {
  local arg="${1:-}"
  if [[ -z "$arg" ]]; then
    TARGETS=("${NAMES[@]}")
    return 0
  fi
  for n in "${NAMES[@]}"; do
    if [[ "$n" == "$arg" ]]; then
      TARGETS=("$arg")
      return 0
    fi
  done
  echo "unknown service: $arg (choose from ${NAMES[*]})"
  return 1
}

start_targets() {
  resolve_node || true
  if [[ "$NPM_BIN" == "npm" && -n "$NODE_BIN" && -x "$(dirname "$NODE_BIN")/npm" ]]; then
    NPM_BIN="$(dirname "$NODE_BIN")/npm"
  fi
  echo "PYTHON_BIN=$PYTHON_BIN"
  echo "NODE_BIN=${NODE_BIN:-<none>}"
  echo "NPM_BIN=$NPM_BIN"
  echo "MISSION_PORT=$MISSION_PORT FRONTEND_PORT=$FRONTEND_PORT"
  cd "$BACKEND_DIR"
  local n
  for n in "${TARGETS[@]}"; do
    start_one "$n"
  done
  sleep 1
  status_targets
}

stop_targets() {
  local n
  for n in "${TARGETS[@]}"; do
    stop_one "$n"
  done
}

status_targets() {
  local n
  for n in "${TARGETS[@]}"; do
    status_one "$n"
  done
}

ACTION="${1:-}"
SERVICE="${2:-}"
LINES="${3:-}"
case "$ACTION" in
  start|stop|restart|status|logs)
    resolve_targets "$SERVICE"
    ;;
  *)
    echo "Usage: $0 {start|stop|restart|status|logs} [main|worker|dingtalk|frontend] [lines]"
    echo "  logs 示例: $0 logs main        # 只跟随后端日志"
    echo "           $0 logs main 200    # 先显示最后 200 行，再持续跟随"
    exit 1
    ;;
esac

case "$ACTION" in
  start)
    start_targets
    ;;
  stop)
    stop_targets
    ;;
  restart)
    stop_targets
    start_targets
    ;;
  status)
    status_targets
    ;;
  logs)
    log_files=()
    for n in "${TARGETS[@]}"; do
      f="$(log_file "$n")"
      if [[ -f "$f" ]]; then
        log_files+=("$f")
      else
        echo "$n: 无日志 $f（服务可能尚未启动过）" >&2
      fi
    done
    if [[ ${#log_files[@]} -eq 0 ]]; then
      echo "没有可查看的日志文件" >&2
      exit 1
    fi
    if [[ -n "$LINES" ]]; then
      if ! [[ "$LINES" =~ ^[0-9]+$ ]]; then
        echo "lines 必须是正整数，例如: $0 logs main 200" >&2
        exit 1
      fi
      tail -n "$LINES" -f "${log_files[@]}"
    else
      tail -f "${log_files[@]}"
    fi
    ;;
esac
