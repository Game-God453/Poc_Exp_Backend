# Unified Platform

统一的 POC/EXP 打包、反向回连与前端事件转发平台。

## 文档入口（先看这里）

- 文档路由标准：`STANDARD.md`
- 给网站前端：`FRONTEND_API.md`
- 给 POC/EXP 开发同学：`POC_EXP_HANDOFF.md`、`MODULE_INTEGRATION.md`

## 如果你是 POC/EXP 后端开发者 

“你只需要看 `POC_EXP_HANDOFF.md` 和 `MODULE_INTEGRATION.md`，不要按 `FRONTEND_API.md` 开发模块后端。”

## 目录约束

所有模块必须放在：

- `unified_platform/program/<module_name>/`

## 本地启动（平台维护者）

### 使用 Docker Compose 部署（推荐）

我们推荐使用 Docker Compose 进行一键部署，不仅方便且自动隔离环境。

```bash
# 后台构建并启动服务
docker compose up -d --build

# 查看运行日志
docker compose logs -f

# 关闭并移除容器
docker compose down
```

服务启动后默认会映射在 `8090` 端口。

### 手动虚拟环境部署

如果你需要进行开发调试，可以使用传统的虚拟环境方式：

```bash
cd unified_platform
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
# 监听地址（服务实际 bind）
export PLATFORM_BIND_HOST="0.0.0.0"
export PLATFORM_BIND_PORT="8090"

# 对前端/目标机暴露的访问地址（二选一）
# 方式 A：只配 host/scheme，自动拼接端口
export PLATFORM_PUBLIC_SCHEME="http"
export PLATFORM_PUBLIC_HOST="127.0.0.1"
# 方式 B：直接给完整地址（优先级最高）
# export PLATFORM_PUBLIC_BASE_URL="http://127.0.0.1:8090"

python3 server.py
```

### 地址相关环境变量说明

- `PLATFORM_BIND_HOST`：`uvicorn` 监听地址，默认 `0.0.0.0`
- `PLATFORM_BIND_PORT`：`uvicorn` 监听端口，默认 `8090`
- `PLATFORM_PUBLIC_SCHEME`：对外地址协议，默认 `http`
- `PLATFORM_PUBLIC_HOST`：对外地址主机名/IP，默认 `127.0.0.1`
- `PLATFORM_PUBLIC_BASE_URL`：完整对外地址（优先级最高，默认按上面三项拼接）

说明：后端返回给前端的 HTTP/WS 地址、以及一键命令里的下载地址，都会基于 `PLATFORM_PUBLIC_BASE_URL`。

## 标准校验

- `GET /api/v1/registry/validate`

不满足 `MODULE_INTEGRATION.md` 的模块将无法通过打包创建流程。
