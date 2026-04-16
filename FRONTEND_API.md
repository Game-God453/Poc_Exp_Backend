# 网站前端对接文档（Unified Platform Backend API）

本文档只面向网站前端开发者。  
你对接的是 `unified_platform/server.py` 提供的平台后端 API。

## 1. 角色边界

- 你是“网站前端”
- 你调用的是“平台后端 API”
- 你不直接调用具体 POC/EXP 模块内部 API

模块内部接口与事件规范，请看 `MODULE_INTEGRATION.md`，前端无需实现。

## 2. 基础地址

示例（本地）：

- HTTP 示例：`http://127.0.0.1:8090`
- WS 示例：`ws://127.0.0.1:8090`

说明：实际地址由后端环境变量控制（见根目录 `README.md`）：

- `PLATFORM_BIND_HOST` / `PLATFORM_BIND_PORT`
- `PLATFORM_PUBLIC_SCHEME` / `PLATFORM_PUBLIC_HOST`
- 或直接 `PLATFORM_PUBLIC_BASE_URL`（最高优先级）

## 3. 模块查询接口

### `GET /api/v1/modules`

用途：获取注册模块列表。

### `GET /api/v1/modules/docs`

用途：获取模块文档信息，供前端做介绍页、详情页。

返回每个模块：

- `module_spec`
- `api_doc_markdown`

### `GET /api/v1/registry/validate`（推荐）

用途：获取模块是否满足平台规范，前端可据此隐藏不可运行模块。

返回结构：

- `results.<module>.valid`: `true/false`
- `results.<module>.issues`: 违规详情列表

## 4. 创建检测任务（生成用户命令）

### `POST /api/v1/bundles/create`

请求体：

```json
{
  "modules": ["meltdown", "bpi"],
  "auto_start": false,
  "ttl_hours": 24
}
```

返回关键字段：

- `command`: 兼容字段，默认主命令
- `commands`: 平台拆分命令列表（推荐使用）
- `session_id`
- `bundle_id`
- `frontend_ws_url`
- `estimated_runtime`

返回示例（截断）：

```json
{
  "command": "curl -fsSL '.../launcher.sh?...' | bash",
  "commands": [
    {
      "platform": "linux",
      "modules": ["vmscape", "flush_reload"],
      "bundle_id": "7cde1d4919bc4d53",
      "session_id": "eaf5b0d58ec54e68a001f777db1bac1d",
      "command": "curl -fsSL '.../launcher.sh?...' | bash",
      "frontend_ws_url": "ws://127.0.0.1:8090/ws/frontend/eaf5b0d58ec54e68a001f777db1bac1d",
      "estimated_runtime_seconds": {"min": 120, "max": 600}
    }
  ]
}
```

`commands` 每项包含：

- `platform`: `linux` 或 `windows`
- `modules`: 该平台可运行的模块子集
- `command`: 对应平台的一键命令
- `estimated_runtime_seconds.min/max`: 该命令预计用时

说明：

- 如果所选模块都能在同一平台运行，`commands` 只有一条
- 如果跨平台，`commands` 会返回两条（linux/windows）

## 5. 会话状态接口

### `GET /api/v1/sessions/{session_id}`

用途：查询 agent 是否在线、前端连接数、模块列表等。

## 6. 控制接口（前端 -> 平台后端）

统一请求体：

```json
{
  "params": {}
}
```

接口：

1. `POST /api/v1/sessions/{session_id}/modules/{module}/start`
2. `POST /api/v1/sessions/{session_id}/modules/{module}/stop`
3. `POST /api/v1/sessions/{session_id}/modules/{module}/reset`
4. `POST /api/v1/sessions/{session_id}/modules/{module}/status`

## 7. 实时消息通道

### 前端订阅

- `WS /ws/frontend/{session_id}`

### 前端可发送消息

```json
{
  "type": "command",
  "action": "start",
  "module": "meltdown",
  "params": {}
}
```

`action` 支持：`start` / `stop` / `reset` / `status`。

### 前端会收到的主要消息类型

- `agent_status`
- `agent_ready`
- `agent_log`
- `agent_error`
- `agent_heartbeat`
- `module_status`
- `module_result`
- `module_event`

说明：

- `module_event.payload` 是模块透传事件，前端按 `module` 分窗口渲染。

## 8. 前端消息格式（重点）

前端收到的每条消息都至少包含：

- `type`: 消息类型
- `timestamp`: 时间戳（ISO8601，部分消息由平台自动补齐）

### 8.1 `frontend_connected`

在前端连上 `WS /ws/frontend/{session_id}` 后立即收到：

```json
{
  "type": "frontend_connected",
  "session_id": "db5272e4eaed4898a67175ea593460e8",
  "agent_connected": false,
  "modules": ["meltdown", "bpi"],
  "timestamp": "2026-03-31T08:00:00Z"
}
```

### 8.2 `agent_status`

agent 上下线：

```json
{
  "type": "agent_status",
  "status": "connected",
  "session_id": "db5272e4eaed4898a67175ea593460e8",
  "timestamp": "2026-03-31T08:00:10Z"
}
```

`status` 取值：`connected` / `disconnected`。

### 8.3 `agent_ready`

agent 建连后上报环境：

```json
{
  "type": "agent_ready",
  "host": "gaoxiang-Legion-R7000P-APH8",
  "python": "3.12.3 (...)",
  "selected_modules": ["meltdown"],
  "timestamp": "2026-03-31T08:00:12Z"
}
```

### 8.4 `agent_heartbeat`

agent 心跳（约每 15 秒）：

```json
{
  "type": "agent_heartbeat",
  "host": "gaoxiang-Legion-R7000P-APH8",
  "selected_modules": ["meltdown"],
  "timestamp": "2026-03-31T08:00:27Z"
}
```

### 8.5 `agent_log`

agent 运行日志：

```json
{
  "type": "agent_log",
  "level": "info",
  "message": "Starting backend: python3 -m uvicorn main:app --host 0.0.0.0 --port 4036",
  "module": "meltdown",
  "timestamp": "2026-03-31T08:00:13Z"
}
```

字段说明：

- `level`: `info` / `warning` / `error`（业务上按字符串处理）
- `module`: 可选

### 8.6 `agent_error`

agent 级别错误：

```json
{
  "type": "agent_error",
  "module": "meltdown",
  "message": "Cannot connect to host 127.0.0.1:4036 ...",
  "timestamp": "2026-03-31T08:00:20Z"
}
```

### 8.7 `module_status`

模块状态变化：

```json
{
  "type": "module_status",
  "module": "meltdown",
  "status": "backend_ready",
  "pid": 165342,
  "log_file": "/.../payload/logs/meltdown-20260331T085152Z.log",
  "timestamp": "2026-03-31T08:00:15Z"
}
```

常见 `status`：

- `venv_creating`
- `venv_ready`
- `dependencies_installing`
- `dependencies_ready`
- `dependencies_failed`
- `runtime_prepared`
- `backend_ready`
- `backend_not_ready`
- `backend_stopped`

### 8.8 `module_result`

模块控制动作返回结果：

```json
{
  "type": "module_result",
  "module": "meltdown",
  "action": "start",
  "result": {
    "ok": true,
    "result": {
      "status": 200,
      "body": {
        "status": "running",
        "demo": "kaslr",
        "pid": 165348
      }
    }
  },
  "timestamp": "2026-03-31T08:00:16Z"
}
```

`action`：`start` / `stop` / `reset` / `status`。

### 8.9 `module_event`

模块事件透传（重点渲染对象）：

```json
{
  "type": "module_event",
  "module": "meltdown",
  "payload": {
    "type": "phase_start",
    "phase": "kaslr",
    "phase_id": 0,
    "message": "Start demo kaslr ...",
    "timestamp": "2026-03-31T08:00:17Z"
  },
  "timestamp": "2026-03-31T08:00:17Z"
}
```

说明：

- `payload` 是模块 `WS /attack` 原样事件（JSON）。
- 对于报告阶段，顺序固定：先 `report_file(markdown)`，后 `attack_complete`。
- 如果模块发来的是非 JSON 文本，平台会包装成：

```json
{
  "type": "module_event",
  "module": "xxx",
  "payload": {
    "type": "raw",
    "data": "original text"
  }
}
```

`payload` 建议按下面字段渲染（与 `frontend_mock` 一致）：

- 通用字段（建议做容错）：
- `payload.type` 事件类型
- `payload.phase_index` 或 `payload.phase_id+1` 阶段序号
- `payload.phase_name` 或 `payload.phase` 阶段名
- `payload.display` 展示文案
- `payload.render` 渲染建议：`plain_text` / `progress_bar` / `markdown`
- `payload.timestamp` 时间

- 常见事件类型：
- `phase_start`
- `phase_progress`（读取 `payload.progress.percent` 作为进度条）
- `phase_complete`
- `log` / `process_output` / `dependency_output`（文本日志）
- `report_file`（读取 `payload.report_file.content` markdown）
- `attack_complete`（读取 `payload.success` 和 `payload.report`）
- `error`

事件示例（进度）：

```json
{
  "type": "module_event",
  "module": "vmscape",
  "payload": {
    "type": "phase_progress",
    "phase_index": 1,
    "phase_name": "environment_build",
    "progress": {"percent": 65},
    "display": "等待 Guest 启动... 32s",
    "render": "progress_bar",
    "timestamp": "2026-04-01T06:58:02Z"
  }
}
```

报告阶段典型事件 1（报告文件）：

```json
{
  "type": "module_event",
  "module": "meltdown",
  "payload": {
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
  },
  "timestamp": "2026-03-31T08:01:00Z"
}
```

报告阶段典型事件 2（完成信号）：

```json
{
  "type": "module_event",
  "module": "meltdown",
  "payload": {
    "type": "attack_complete",
    "success": true,
    "report": {
      "report_id": "uuid",
      "module": "meltdown",
      "summary": "...",
      "findings": [],
      "artifacts": []
    },
    "timestamp": "2026-03-31T08:01:01Z"
  },
  "timestamp": "2026-03-31T08:01:01Z"
}
```

说明：当前接入模块中，`payload.type = "attack_complete"` 的 `success` 语义为“漏洞结论”：
- `true`：检测到与该 PoC/EXP 设计一致的漏洞现象（判定存在漏洞）
- `false`：本次运行未观测到足够证据（未确认漏洞）

### 8.10 `agent_passthrough`

当 agent 发来未知 `type`，平台会包成：

```json
{
  "type": "agent_passthrough",
  "payload": {"...": "..."},
  "timestamp": "2026-03-31T08:00:30Z"
}
```

### 8.11 `error` / `warning`（前端 WS 控制面）

这两类是前端向 `ws/frontend` 发送非法/无效请求时，平台直接回给前端的控制面消息：

```json
{
  "type": "error",
  "message": "Agent is offline",
  "timestamp": "2026-03-31T08:00:40Z"
}
```

```json
{
  "type": "warning",
  "message": "Unknown frontend message type: xxx",
  "timestamp": "2026-03-31T08:00:41Z"
}
```

另外，平台也会在模块事件协议违规时发送 `error`/`warning`，例如：

- 收到 `attack_complete` 但之前没有 `report_file(markdown)`：`type = error`
- 收到了 `report_file` 但 `format/content` 不合法：`type = warning`

## 9. 前端最小流程

1. 调用 `POST /api/v1/bundles/create`，拿到 `session_id` 和 `commands`
2. 把平台返回命令展示给用户执行
3. 连接 `WS /ws/frontend/{session_id}`
4. 发 `start` 命令
5. 监听 `module_event`/`module_result`/`agent_status` 渲染页面
6. `agent_heartbeat` 不建议直接刷日志，建议做保活状态灯
