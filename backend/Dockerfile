# ============================================================
# FastAPI 后端 Docker 镜像
# 基础镜像: Python 3.12 (Slim)
# ============================================================

FROM python:3.12-slim

# 设置工作目录
WORKDIR /app

# 安装系统依赖（gcc 用于编译某些 Python 包，libpq-dev 用于 PostgreSQL 连接）
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# 复制依赖文件并安装 Python 依赖
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 复制后端源码到容器
COPY src/ ./src/

# 暴露服务端口
EXPOSE 8000

# 启动 Uvicorn 服务器
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
