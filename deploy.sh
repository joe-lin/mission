#!/usr/bin/env bash
set -euo pipefail

echo "==> 登录 GHCR"
echo "${GHCR_TOKEN:?GHCR_TOKEN 未传入}" | docker login ghcr.io -u "${GHCR_USER:?GHCR_USER 未传入}" --password-stdin

cd /home/ubuntu/mission

echo "==> 收紧 .env 凭据权限"
if [[ -f .env ]]; then
  chmod 600 .env
fi

echo "==> 确认 TAG 配置"
docker compose --env-file .env config | grep -E "image:"

echo "==> 准备 codebuddy 运行环境"
# codebuddy 是 Node 脚本（#!/usr/bin/env node），镜像内不自带 node。
# docker-compose.yml 已整体挂载宿主 ~/.npm-global，并在容器启动时软链
# node / codebuddy 到 /home/appuser/bin。这里只保证 node 二进制存在且为最新。
NPM_GLOBAL="${NPM_GLOBAL:-/home/ubuntu/.npm-global}"
NODE_BIN="${NODE_BIN:-/usr/bin/node}"
[[ -x "$NODE_BIN" ]] || { echo "宿主机未找到 node: $NODE_BIN" >&2; exit 1; }
mkdir -p "$NPM_GLOBAL"
host_node_ver="$($NODE_BIN --version 2>/dev/null || echo '')"
copied_node="$NPM_GLOBAL/node"
need_copy=0
if [[ ! -x "$copied_node" ]]; then
  need_copy=1
else
  copied_ver="$($copied_node --version 2>/dev/null || echo '')"
  [[ "$copied_ver" != "$host_node_ver" ]] && need_copy=1
fi
if [[ "$need_copy" -eq 1 ]]; then
  echo "==> 拷贝 node $host_node_ver -> $copied_node (cp -L 解引用)"
  cp -L "$NODE_BIN" "$copied_node"
  chmod 755 "$copied_node"
else
  echo "==> node 已存在且版本一致 ($host_node_ver)，跳过拷贝"
fi
[[ -e "$NPM_GLOBAL/bin/codebuddy" ]] || { echo "未找到 codebuddy: $NPM_GLOBAL/bin/codebuddy" >&2; exit 1; }

echo "==> 拉取镜像（仅 mission，避免 logto/postgres 重复拉取阻塞部署）"
docker compose --env-file .env pull mission

echo "==> 数据库迁移"
# 必须在 backend/ 目录执行；生产用 settings.DB_URI (PostgreSQL)。
docker compose --env-file .env run --rm mission \
  sh -c "cd /app/backend && alembic upgrade head"

echo "==> 启动"
# --force-recreate 保证新镜像/新环境变量生效（codebuddy 软链在 command 里重建）
docker compose --env-file .env up -d --remove-orphans --force-recreate

echo "==> 验收"
sleep 8
docker compose --env-file .env ps
docker inspect -f '{{.Name}} {{.Config.Image}}' $(docker ps -q)

echo "==> 验证 codebuddy 可用性"
# 用 compose exec -T（非 TTY）：CI 经 SSH 调用无交互终端，不能用 -it。
docker compose --env-file .env exec -T mission sh -c \
  "which node && node --version && which codebuddy && cd /app/backend && python -c 'from agent.adapters.registry import check; r=check(\"codebuddy-json\"); print(\"adapter_check=\", r); assert r is None'"

echo "==> 部署前端静态资源"
FRONTEND_VERSION="${FRONTEND_VERSION:-unknown}"
FRONTEND_ROOT="${FRONTEND_ROOT:-/home/ubuntu/mission/frontend}"
FRONTEND_ARCHIVE="${FRONTEND_ARCHIVE:-/home/ubuntu/mission/frontend-dist-${FRONTEND_VERSION}.tar.gz}"

if [[ ! -f "$FRONTEND_ARCHIVE" ]]; then
  if [[ "${FRONTEND_REQUIRED:-0}" == "1" ]]; then
    echo "未找到前端产物: $FRONTEND_ARCHIVE" >&2
    exit 1
  fi
  echo "未找到前端产物，跳过前端部署（手动模式）"
else
  mkdir -p "$FRONTEND_ROOT"
  stage="$(mktemp -d "${FRONTEND_ROOT}/.dist.XXXXXX")"
  trap 'rm -rf "$stage"' EXIT
  tar -xzf "$FRONTEND_ARCHIVE" -C "$stage"
  [[ -f "$stage/index.html" ]] || { echo "前端产物缺少 index.html: $FRONTEND_ARCHIVE" >&2; exit 1; }

  rm -rf "${FRONTEND_ROOT}/dist.old"
  if [[ -d "${FRONTEND_ROOT}/dist" ]]; then
    mv "${FRONTEND_ROOT}/dist" "${FRONTEND_ROOT}/dist.old"
  fi
  mv "$stage" "${FRONTEND_ROOT}/dist"
  rm -rf "${FRONTEND_ROOT}/dist.old"
  trap - EXIT
  rm -f "$FRONTEND_ARCHIVE"
  echo "前端已部署: ${FRONTEND_ROOT}/dist (${FRONTEND_VERSION})"
fi
