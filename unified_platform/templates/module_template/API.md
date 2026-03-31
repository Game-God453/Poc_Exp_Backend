# {{MODULE_NAME}} API.md

## 必选接口

- `POST /attack/start`
- `POST /attack/stop`
- `POST /attack/reset`
- `GET /attack/status`
- `WS /attack`（必选）

## 报告返回要求

检测结束后必须可获取报告（事件流或 `/attack/status`）。
