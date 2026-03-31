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

```bash
cd unified_platform
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export PLATFORM_PUBLIC_BASE_URL="http://127.0.0.1:8090"
python3 server.py
```

## 标准校验

- `GET /api/v1/registry/validate`

不满足 `MODULE_INTEGRATION.md` 的模块将无法通过打包创建流程。
