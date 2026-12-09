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

WORKDIR /app

# 1) 先把依赖描述文件单独拷进来，命中缓存时业务代码改动不重装依赖
COPY backend/pyproject.toml /app/pyproject.toml
# 有锁文件就一起拷（uv.lock / poetry.lock），可加速并保证可复现
# COPY backend/uv.lock /app/uv.lock

# 2) 装依赖：优先用 uv（快 10 倍以上），没有则回落到 pip
RUN pip install --no-cache-dir --upgrade pip \
    && (pip install --no-cache-dir uv \
        && uv pip install --system --extra v2 -r /app/pyproject.toml \
        || pip install --no-cache-dir "/app/pyproject.toml[v2]")

# 3) 再拷源码，放最后保证前面层的缓存不被频繁击穿
COPY backend /app/backend

# 让 import 能用 app.main:app 这种写法
ENV PYTHONPATH=/app

# 监听端口：与 compose / 云托管控制台保持一致
EXPOSE 8003

# 入口在 backend/app/main.py，模块路径为 app.main
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8003", "--workers", "2"]