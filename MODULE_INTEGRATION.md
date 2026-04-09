# POC/EXP 模块接入文档（给模块开发者）

本文档只面向 POC/EXP 程序开发者。  
目标是让你的模块能被 unified_platform 主程序统一打包、统一控制、统一转发到网站前端。

在开始改代码前，请先看：

- `SELFTEST_GUIDE.md`（模块自测程序使用说明）

## 1. 目录与文件强制要求

模块必须放在：

- `unified_platform/program/<module_name>/`

模块根目录必须包含：

1. `module_spec.json`
2. `API.md`
3. `scripts/one_click_start.sh`
4. `requirements.txt` 或 `api_server/requirements.txt` 或 `backend/requirements.txt`

## 2. `module_spec.json` 规范

示例：

```json
{
  "module": "meltdown",
  "platforms": ["linux", "windows"],
  "estimated_runtime_seconds": {"min": 60, "max": 180},
  "phase_count": 4,
  "event_stream": {
    "path": "/attack",
    "protocol": "websocket"
  }
}
```

强制字段：

- `platforms`: 仅允许 `linux`、`windows`
- `estimated_runtime_seconds.min`
- `estimated_runtime_seconds.max`
- `phase_count`: 整数且大于 2
- `event_stream.path`: 必须是 `/attack`
- `event_stream.protocol`: 必须是 `websocket`

可选字段（需要提权时）：

```json
"sudo": {
  "required": true,
  "env_var": "VMSCAPE_SUDO_PWD",
  "prompt": "This module needs sudo privileges."
}
```

说明：
- `sudo.required=true` 时，平台生成的一键启动命令会在用户端提示输入一次密码。
- 密码会写入 `sudo.env_var` 指定的环境变量，供模块后端读取使用。

## 3. 模块控制接口（你必须实现）

你的服务必须提供以下 HTTP 接口：

1. `POST /attack/start`
2. `POST /attack/stop`
3. `POST /attack/reset`
4. `GET /attack/status`

约束：

- 控制协议固定为 HTTP
- 不支持 Socket.IO / WebSocket 控制接口替代

`GET /attack/status` 至少应返回：

- 当前状态（idle/running/stopped/error）
- 最近一次执行摘要
- 最近一次报告摘要（如果有）

## 4. 模块事件流（你必须实现）

统一事件流：

- `WS /attack`

约束：

- 全阶段事件必须走 WebSocket
- 不允许 HTTP 轮询、Socket.IO 或其它协议

## 5. 阶段事件规范（强制）

执行检测必须按阶段输出事件，且：

1. 第一阶段固定 `environment_build`
2. 最后一阶段固定 `report_generation`
3. 中间阶段可自定义

每个阶段事件必须包含：

- `phase_index`（从 1 开始）
- `phase_name`
- `display`（希望前端展示的内容）
- `render`（渲染提示，如 `plain_text` / `animation` / `chart` / `progress_bar`）
- `timestamp`（ISO8601）

## 6. 第一阶段进度上报（强制）

`environment_build` 阶段必须定期推送进度：

```json
{
  "type": "phase_progress",
  "phase_index": 1,
  "phase_name": "environment_build",
  "progress": {"percent": 35},
  "display": "环境依赖构建中",
  "render": "progress_bar",
  "timestamp": "2026-03-31T08:00:00Z"
}
```

## 7. 最后一阶段报告产出（强制）

最后阶段 `report_generation` 的完成顺序固定为两步：

1. 先通过 `WS /attack` 发送报告文件事件（Markdown）
2. 再发送完成事件 `attack_complete`

### 7.1 报告文件事件（必须先发）

```json
{
  "type": "report_file",
  "phase_index": 4,
  "phase_name": "report_generation",
  "report_file": {
    "name": "report.md",
    "format": "markdown",
    "content": "# 检测报告\\n\\n..."
  },
  "display": "报告已生成",
  "render": "markdown",
  "timestamp": "2026-03-31T08:01:00Z"
}
```

约束：

- `report_file.format` 必须是 `markdown`
- `report_file.content` 必须是完整 Markdown 文本内容（不是文件路径）

### 7.2 完成事件（必须后发）

检测结束时必须生成报告摘要对象并发送完成事件：

```json
{
  "report_id": "uuid",
  "module": "your_module",
  "success": true,
  "started_at": "2026-03-31T08:00:00Z",
  "finished_at": "2026-03-31T08:01:00Z",
  "summary": "...",
  "findings": [],
  "artifacts": []
}
```

```json
{
  "report_id": "uuid",
  "module": "your_module",
  "success": true,
  "started_at": "2026-03-31T08:00:00Z",
  "finished_at": "2026-03-31T08:01:00Z",
  "summary": "...",
  "findings": [],
  "artifacts": []
}
```

然后发送 `attack_complete`：

```json
{
  "type": "attack_complete",
  "success": true,
  "report": {"...": "..."},
  "timestamp": "2026-03-31T08:01:00Z"
}
```

## 8. 注册表填写要求（module_registry.json）

平台会从 `module_registry.json` 读取模块启动与控制信息。  
你需要保证你的条目符合以下固定模式：

- `source_dir`: 仅填模块目录名（不能带路径分隔符）
- `event_stream.type`: `websocket_json`
- `event_stream.url`: 必须以 `/attack` 结尾
- `control.start/stop/reset/status`: 必须是 HTTP，且路径固定：
  - `start`: `POST /attack/start`
  - `stop`: `POST /attack/stop`
  - `reset`: `POST /attack/reset`
  - `status`: `GET /attack/status`

## 9. 依赖隔离与运行环境

平台会为每个模块创建独立虚拟环境：

- `payload/module_venvs/<module>/`

并在该 venv 安装模块 requirements。  
你只需要保证 requirements 完整可安装，不依赖系统全局 Python 环境。

## 10. 开发自测建议

1. 先阅读 `SELFTEST_GUIDE.md`
2. 再运行平台自测脚本（推荐）：
   `python3 unified_platform/tools/module_selftest.py`
3. 调用 `GET /api/v1/registry/validate` 看标准校验结果
4. 调用 `POST /api/v1/bundles/create` 验证是否可打包
5. 用你们实际网站前端（或自建 WS 调试客户端）走一遍 start/stop/reset/status 与 WS 事件流

自测脚本能力：
- 自动扫描 `unified_platform/program/*` 并列出可自测模块
- 交互选择一个模块后，自动启动模块后端并模拟 `start/status/stop/reset`
- 连接 `WS /attack` 校验阶段事件、`report_file` 与 `attack_complete` 顺序
- 生成 Markdown 报告到 `unified_platform/selftest_reports/`
