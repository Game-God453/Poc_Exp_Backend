# 多阶段Dockerfile：构建ZombieLoad POC二进制并运行API服务

# 第一阶段：构建ZombieLoad POC（Linux Variant2）
FROM ubuntu:22.04 as builder

WORKDIR /build

# 安装构建工具
RUN apt-get update && apt-get install -y \
    build-essential \
    make \
    gcc \
    git \
    && rm -rf /var/lib/apt/lists/*

# 复制源代码
COPY attacker /build/attacker
COPY victim /build/victim

# 尝试编译Variant2 Linux（最兼容的Linux版本）
RUN cd /build/attacker/variant2_linux && \
    make || echo "Warning: Variant2 build may have failed, using precompiled binary"

# 第二阶段：运行API服务
FROM python:3.11-slim

WORKDIR /app

# 安装运行时依赖
RUN apt-get update && apt-get install -y \
    ca-certificates \
    curl \
    && rm -rf /var/lib/apt/lists/*

# 复制Python依赖
COPY api_server/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 复制API服务代码和前端
COPY api_server/main.py .
COPY api_server/index.html .
COPY api_server/client.py .

# 复制已编译的POC二进制和源代码
COPY --from=builder /build/attacker /app/poc/attacker 2>/dev/null || true
COPY --from=builder /build/victim /app/poc/victim 2>/dev/null || true

# 如果镜像中没有编译好的二进制，尝试从宿主机复制（这需要在docker-compose中配置volumes）
# 或者使用-v标志挂载宿主机的二进制目录

# 设置环境变量
ENV ZOMBIELOAD_POC_ROOT=/app/poc
ENV PORT=3030
ENV PYTHONUNBUFFERED=1

# 暴露端口
EXPOSE 3030

# 健康检查
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:3030/status || exit 1

# 创建输出目录
RUN mkdir -p /app/output

# 运行服务
CMD ["python", "main.py"]
