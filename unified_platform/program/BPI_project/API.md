# BPI 攻击服务 API 文档

## 概述

BPI 模块对接统一平台后，必须提供固定的 HTTP 控制接口和 WebSocket 事件流，用于启动、停止、重置和监控攻击执行。

## 基础地址

- HTTP: `http://localhost:3031`
- WebSocket: `ws://localhost:3031/attack`

## HTTP 接口

### GET /attack/status

返回当前状态与最近结果摘要。

响应示例：

```json
{
  "status": "idle",
  "recent_execution_summary": null,
  "recent_report_summary": null,
  "timestamp": "2026-04-01T03:00:00Z"
}
```

`status` 取值为 `idle`、`running`、`stopped`、`error`。

### POST /attack/start

启动一次攻击执行。建议使用 JSON 请求体传递配置。

请求示例：

```json
{
  "config": {
    "instruction_type": "jump"
  }
}
```

### POST /attack/stop

停止当前攻击。

### POST /attack/reset

重置当前状态和最近一次执行结果。

### GET /attack/results

兼容接口，用于查看最近一次执行的结构化结果。

## WebSocket 事件流

连接 `ws://localhost:3031/attack` 后，服务通过 JSON 推送阶段和结果事件。

支持的常见事件类型：

- `phase_start`
- `phase_progress`
- `phase_complete`
- `instruction_start`
- `instruction_results`
- `status_message`
- `error`
- `heartbeat`
- `report_file`
- `attack_complete`

## 阶段规范

阶段顺序必须与统一平台保持一致：

1. `environment_build`
2. 中间阶段可按 PoC 输出定义
3. `report_generation`

阶段事件至少应包含：

- `phase_index`
- `phase_name`
- `display`
- `render`
- `timestamp`

### 环境构建进度示例

```json
{
  "type": "phase_progress",
  "phase_index": 1,
  "phase_name": "environment_build",
  "progress": {"percent": 35},
  "display": "环境依赖构建中",
  "render": "progress_bar",
  "timestamp": "2026-04-01T03:00:10Z"
}
```

### 报告文件事件示例

```json
{
  "type": "report_file",
  "phase_index": 7,
  "phase_name": "report_generation",
  "report_file": {
    "name": "report.md",
    "format": "markdown",
    "content": "# 检测报告\n\n..."
  },
  "display": "报告已生成",
  "render": "markdown",
  "timestamp": "2026-04-01T03:05:00Z"
}
```

### 完成事件示例

```json
{
  "type": "attack_complete",
  "success": true,
  "report": {
    "report_id": "uuid",
    "module": "BPI_project",
    "started_at": "2026-04-01T03:00:00Z",
    "finished_at": "2026-04-01T03:05:00Z",
    "summary": "...",
    "findings": [],
    "artifacts": []
  },
  "timestamp": "2026-04-01T03:05:01Z"
}
```

## 启动说明

推荐使用 [scripts/one_click_start.sh](scripts/one_click_start.sh) 启动后端。