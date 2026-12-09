# mission — FastAPI 服务
# 构建上下文 = 仓库根目录（CI 里 context: . 正好对应）
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_INDEX_URL=https://mirrors.cloud.tencent.com/pypi/simple

# 时区
ENV TZ=Asia/Shanghai
RUN ln -snf /usr/share/zoneinfo/$TZ /etc/localtime && echo $TZ > /etc/timezone

# 非 root 运行身份：GID 1001 与宿主机 ubuntu 主组对齐，UID 10001 避开宿主 1000
RUN groupadd --system --gid 1001 appgroup && \
    useradd --system --uid 1000 --gid appgroup --create-home --shell /sbin/nologin appuser

# 工作目录
WORKDIR /app

# 1) 先把依赖描述文件单独拷进来，命中缓存时业务代码改动不重装依赖
COPY backend/pyproject.toml /app/pyproject.toml
# 有锁文件就一起拷（uv.lock / poetry.lock），可加速并保证可复现
# COPY backend/uv.lock /app/uv.lock

# 2) 装依赖：优先用 uv（快），失败回落 pip
# v2 = FastAPI 运行时 + PG 驱动；rag = LLM 后端（agent/llm/factory.py 依赖 praison/langchain）。
# 两者都要装：生产聊天走 praison，缺 rag 会在 LLMService._load_invoker 抛 AgentRunError。
RUN pip install --no-cache-dir --upgrade pip \
    && (pip install --no-cache-dir uv \
        && uv pip install --system --extra v2 --extra rag -r /app/pyproject.toml \
        || pip install --no-cache-dir "/app/pyproject.toml[v2,rag]")

# 3) 再拷源码，放最后保证前面层的缓存不被频繁击穿
COPY --chown=appuser:appgroup backend /app/backend

# backend 是外壳：app / agent / dependencies 都在其中
# 软链让 uvicorn app.main:app 与内部 from app.api.v1 都对得上
RUN ln -sfn /app/backend /app/app && chown -h appuser:appgroup /app/app

# 让 import 能用 app.main:app，也能用裸顶层 dependencies / agent
ENV PYTHONPATH=/app:/app/backend
ENV TZ=Asia/Shanghai

# 运行期目录
RUN mkdir -p /app/logs && chown -R appuser:appgroup /app

# 监听端口：与 compose / 云托管控制台保持一致
EXPOSE 8003

# 以非 root 身份运行
USER appuser

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8003", "--workers", "2"]
