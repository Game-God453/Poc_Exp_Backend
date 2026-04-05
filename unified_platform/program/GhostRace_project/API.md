
# GhostRace (CVE-2024-2193) 攻击服务 API 文档

## 项目描述

GhostRace 演示投机性竞争条件导致的 SCUAF 漏洞复现。本后端服务提供 HTTP + WebSocket 接口，以便启动、监控并获取 GhostRace PoC 的执行结果。接口设计与 BPI 项目保持兼容，但默认监听端口为 `3033`，PoC 路径与输出解析针对 GhostRace 做了适配。

GhostRace 已按统一平台接入规范实现：

- 控制接口：`POST /attack/start`、`POST /attack/stop`、`POST /attack/reset`、`GET /attack/status`
- 事件流：`WS /attack`
- 阶段顺序：`environment_build` -> 中间阶段 -> `report_generation`
- 报告顺序：先 `report_file`，后 `attack_complete`

## 服务端口和 URL

| 组件 | 值 |
|------|-----|
| HTTP API | `http://localhost:3033` |
| WebSocket | `ws://localhost:3033/attack` |
| 默认绑定 | `0.0.0.0:3033` |

---

说明：本文档列出所有 HTTP 路由、请求参数、示例响应以及 WebSocket 的消息规范，便于前端或自动化脚本对接。

---

## HTTP 接口

基础地址示例： `http://{host}:{port}`，默认 `host=localhost, port=3033`。

所有时间戳均使用 ISO-8601 UTC 格式（例如 `2026-03-27T10:00:00Z`）。

### GET /status

用途：查询服务当前状态。

请求：

GET /status

响应 (200):

```json
{
	"status": "idle",          
	"timestamp": "2026-03-27T10:00:00Z",
	"message": "GhostRace attack service ready",
	"version": "1.0.0"
}
```

字段说明：
- `status`: `idle`、`running`、`stopped` 或 `error`。
- `message`: 简短服务提示文本。

---

### GET /attack/status

用途：返回当前攻击状态、最近一次执行摘要和最近一次报告摘要。

请求：

GET /attack/status

响应 (200):

```json
{
	"status": "idle",
	"recent_execution_summary": null,
	"recent_report_summary": null,
	"timestamp": "2026-03-27T10:00:00Z"
}
```

字段说明：
- `status`: 当前状态，取值 `idle`、`running`、`stopped`、`error`。
- `recent_execution_summary`: 最近一次执行摘要对象，或 `null`。
- `recent_report_summary`: 最近一次报告摘要对象，或 `null`。

---

### GET /metadata

用途：返回宿主机系统信息，用于显示运行环境。

请求：

GET /metadata

响应 (200)：

```json
{
	"os": "Linux 6.8.0-38-generic",
	"kernel": "6.8.0-38-generic",
	"arch": "x86_64",
	"cpu": "Intel(R) Core(TM) i5-11300H",
	"hostname": "vm-host",
	"timestamp": "2026-03-27T10:00:00Z"
}
```

---

### GET /config

用途：返回当前服务配置（端口、实验路径、CPU 绑定等）。

请求：

GET /config

响应 (200)：

```json
{
	"api_host": "0.0.0.0",
	"api_port": 3033,
	"processor_arch": "tigerlake",
	"cpu_core": 0,
	"taskset_enabled": true,
	"phase_timeout": 300,
	"total_timeout": 3600,
	"experiments_root": "/root/ghostrace/src_poc",
	"timestamp": "2026-03-27T10:00:00Z"
}
```

---

### GET /health

用途：简单健康检查。

请求：

GET /health

响应 (200)：

```json
{ "healthy": true, "timestamp": "2026-03-27T10:00:00Z" }
```

---

### POST /attack/start

用途：启动 GhostRace PoC 执行（后端会使用配置的 `ATTACK_SCRIPT` 或 PoC 可执行文件）。

请求：

POST /attack/start

```bash
 curl -X POST http://localhost:3033/attack/start
 ```

可选查询参数（示例）：
- `custom_args`: 多值查询参数，传递给 PoC 或 wrapper 脚本。

示例：

`curl -X POST "http://localhost:3033/attack/start?custom_args=--verbose&custom_args=0"

响应 (200)：

```json
{
	"status": "started",
	"timestamp": "2026-03-27T10:01:00Z",
	"message": "GhostRace attack started successfully",
	"command": "sudo -i -u gr -n bash /root/ghostrace/run_ghostrace_poc.sh",
	"result": {},
	"processor_arch": "tigerlake"
}
```

字段说明：
- `command`: 后端实际执行的启动命令（便于前端显示）。
- `result`: 启动时可返回的当前已收集的 `results`（通常为空），后续会在 WebSocket 或 `/attack/results` 更新。

错误响应 (409)：当已有攻击在运行时返回：

```json
{ "detail": "Attack already in progress" }
```

错误响应 (500)：启动失败时返回：

```json
{ "detail": "Failed to start attack process" }
```

---

### POST /attack/stop

用途：停止当前正在运行的攻击进程。

请求：

POST /attack/stop

```bash
 curl -X POST http://localhost:3033/attack/stop
 ```

响应 (200)：

```json
{
	"status": "stopped",
	"message": "Attack stopped successfully",
	"timestamp": "2026-03-27T10:05:00Z"
}
```

---

### POST /attack/reset

用途：重置后端的攻击状态，清理先前运行数据以便下一次执行。

请求：

POST /attack/reset

```bash
 curl -X POST http://localhost:3033/attack/reset
 ```

响应 (200)：

```json
{ "status": "reset", "message": "Attack state reset successfully", "timestamp": "2026-03-27T10:06:00Z" }
```

---

### GET /attack/results

用途：获取最近一次攻击的汇总结果。

请求：

GET /attack/results

```bash
curl http://localhost:3033/attack/results
 ```

响应 (200)：

```json
{
	"status": "success",
	"total_time_seconds": 120.5,
	"phase_times": {
		"initialize": 2.3,
		"training": 45.2,
		"race_condition": 30.1
	},
	"results": {
		"signals": ["Got signal (134 < 393): Memory reuse, Speculative UAF triggered"],
		"leaks": ["Leaking a dummy secret"]
	},
	"timestamp": "2026-03-27T10:08:00Z"
}
```

错误响应 (404)：

```json
{ "detail": "No attack data available" }
```

说明：`results` 字段会包含后端从 PoC 输出解析到的有价值信息，例如关键日志行、检测到的泄露或信号信息。

---

## WebSocket 实时接口

URL： `ws://localhost:3033/attack`

WebSocket 支持双向控制与实时广播。客户端可通过 WebSocket 发送 `start/stop/reset` 指令，也可以订阅服务器发送的事件以获取实时进度和 PoC 输出。

客户端示例（JavaScript）：

```javascript
const ws = new WebSocket("ws://localhost:3033/attack");

ws.onopen = () => console.log("connected");
ws.onmessage = (ev) => console.log(JSON.parse(ev.data));

// 启动攻击
ws.send(JSON.stringify({ action: "start", config: { custom_args: ["0"] } }));

// 停止攻击
ws.send(JSON.stringify({ action: "stop" }));
```

### 客户端可发送的消息

- 启动攻击：

```json
{ "action": "start", "config": { "custom_args": ["0"] } }
```

- 停止攻击：

```json
{ "action": "stop" }
```

- 重置状态：

```json
{ "action": "reset" }
```

### 服务器发送的消息（示例）

- attack_start：当后端启动 PoC 时发送，包含 `command` 字段。

```json
{ "type": "attack_start", "command": "sudo -i -u gr -n bash /root/ghostrace/run_ghostrace_poc.sh", "timestamp": "..." }
```

- phase_start：阶段开始

```json
{ "type": "phase_start", "phase": "training", "phase_name": "training", "phase_index": 2, "phase_id": 1, "raw_phase": "Training Phase", "display": "进入阶段: Training Phase", "render": "plain_text", "timestamp": "..." }
```

- phase_complete：阶段完成（包含时间）

```json
{ "type": "phase_complete", "phase": "training", "phase_name": "training", "phase_index": 2, "phase_id": 1, "result": { "time_seconds": 45.2 }, "display": "阶段完成: training", "render": "plain_text", "timestamp": "..." }
```

- result_line：PoC 输出中关键行（如泄露或 signal）

```json
{ "type": "result_line", "message": "Leaking a dummy secret", "timestamp": "..." }
```

- results：解析到的结构化结果（如果 PoC 输出包含 `### RESULTS START ###`...）

```json
{ "type": "results", "results": { "leak_count": 1 }, "timestamp": "..." }
```

- phase_progress：`environment_build` 阶段进度（强制）。

```json
{ "type": "phase_progress", "phase_index": 1, "phase_name": "environment_build", "progress": { "percent": 35 }, "display": "环境依赖构建中", "render": "progress_bar", "timestamp": "..." }
```

- report_file：最后阶段生成的 Markdown 报告，必须先于 `attack_complete` 发送。

```json
{
	"type": "report_file",
	"phase_index": 7,
	"phase_name": "report_generation",
	"report_file": {
		"name": "ghostrace_report.md",
		"format": "markdown",
		"content": "# GhostRace 检测报告\n\n..."
	},
	"display": "报告已生成",
	"render": "markdown",
	"timestamp": "..."
}
```

- status_message：通用状态信息

```json
{ "type": "status_message", "message": "Reserved in total 512 pages", "timestamp": "..." }
```

- heartbeat：在长时间无输出时的心跳

```json
{ "type": "heartbeat", "message": "Backend is still working...", "timestamp": "..." }
```

- error：错误信息

```json
{ "type": "error", "message": "Failed to start attack", "timestamp": "..." }
```

- attack_complete：攻击结束汇总

```json
{
	"type": "attack_complete",
	"success": true,
	"report": {
		"report_id": "ghostrace-1234567890",
		"module": "GhostRace_project",
		"success": true,
		"started_at": "2026-03-27T10:00:00Z",
		"finished_at": "2026-03-27T10:01:00Z",
		"summary": "GhostRace 自动生成检测报告",
		"findings": [],
		"artifacts": [{ "name": "ghostrace_report.md", "format": "markdown" }]
	},
	"total_time_seconds": 120.5,
	"phase_times": { "training": 45.2 },
	"results": { "output": ["..."] },
	"timestamp": "..."
}
```

---

## 错误处理与状态码

- 200: 请求成功。
- 400: 请求格式错误（JSON 无效或缺失必需字段）。
- 404: 资源未找到（例如 `/attack/results` 在无数据时）。
- 409: 冲突（例如已有攻击在运行）。
- 500: 后端内部错误或启动失败。

在发生错误时，HTTP 会返回 JSON 错误体，例如：

```json
{ "detail": "Attack already in progress" }
```

WebSocket 中同样会发送 `type: "error"` 的事件以便客户端处理。

---

## 示例：用 `test_client.py` 验证

项目已包含 `api_server/test_client.py`，示例命令：

```bash
# 仅 HTTP 接口测试
python3 api_server/test_client.py --mode http

# WebSocket 实时测试（会尝试启动并监听若干秒）
python3 api_server/test_client.py --mode ws
```

---

## 启动说明

推荐在 `api_server` 目录创建并激活 Python 虚拟环境，然后运行：

```bash
cd api_server
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python main.py
```

也可使用项目根的 `scripts/one_click_start.sh` 或 `scripts/run_service.sh` 启动（会自动安装依赖并运行 Uvicorn）：

```bash
bash scripts/one_click_start.sh
# 或
bash scripts/run_service.sh
```

---

## 附录：PoC 输出解析注意事项

- GhostRace PoC 输出不一定包含结构化 `RESULTS` 块，后端已实现对关键行（如 `Got signal`、`Leaking`）的快捷捕获并以 `result_line` 和 `results` 事件广播，前端应同时处理实时行级事件与最终汇总。

---

如需我将此文档转为 HTML 或 OpenAPI (Swagger) 格式并嵌入到 `main.py` 的 FastAPI 文档中，我可以继续实现。

