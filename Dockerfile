# syntax=docker/dockerfile:1.7
# mission — FastAPI 服务（方案 C：多阶段构建）
# 构建上下文 = 仓库根目录（CI 里 context: . 正好对应）

# ============ Stage 1: builder —— 只负责装依赖 ============
FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_INDEX_URL=https://mirrors.cloud.tencent.com/pypi/simple

# 依赖装进独立 venv，而不是系统 site-packages；runtime 只拷这个目录
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

WORKDIR /build
# 依赖描述文件单独拷入，业务代码改动不重装依赖（保留原有缓存优化）
COPY backend/pyproject.toml /build/deps/pyproject.toml
RUN pip install --no-cache-dir --upgrade pip \
    && cd /build/deps \
    && pip install --no-cache-dir --retries 5 ".[v2,rag,market,dingtalk]" \
    && find /opt/venv -type d -name __pycache__ -prune -exec rm -rf {} + \
    && find /opt/venv -type f -name '*.pyc' -delete

# ============ Stage 2: runtime —— 只保留运行所需 ============
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_INDEX_URL=https://mirrors.cloud.tencent.com/pypi/simple \
    TZ=Asia/Shanghai \
    PATH="/opt/venv/bin:$PATH"

# 时区
RUN ln -snf /usr/share/zoneinfo/$TZ /etc/localtime && echo $TZ > /etc/timezone

# 非 root 运行身份（与现状一致：GID 1001 对齐宿主，UID 1000）
RUN groupadd --system --gid 1001 appgroup && \
    useradd --system --uid 1000 --gid appgroup --create-home --shell /sbin/nologin appuser

# 核心瘦身点：从 builder 拷贝已装好依赖的 venv；不带 pip 缓存与构建工具链
COPY --from=builder /opt/venv /opt/venv

# 业务代码
WORKDIR /app
COPY --chown=appuser:appgroup backend /app/backend

# 软链让 uvicorn app.main:app 与内部 from app.api.v1 都对得上
RUN ln -sfn /app/backend /app/app && chown -h appuser:appgroup /app/app

# import 路径：裸顶层 dependencies / agent 也要能解析
ENV PYTHONPATH=/app:/app/backend

# 运行期目录
RUN mkdir -p /app/logs && chown -R appuser:appgroup /app

EXPOSE 8003

USER appuser

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8003", "--workers", "2"]
