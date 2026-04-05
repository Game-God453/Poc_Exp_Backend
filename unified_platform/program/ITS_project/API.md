# ITS (CVE-2024-28956) 攻击服务 API 文档

## 概述

ITS 服务提供统一平台要求的 HTTP 控制接口与 WebSocket 事件流，用于启动、监控和停止 ITS PoC。默认监听 `0.0.0.0:3032`，并且单次执行在 120 秒后强制停止。

## 地址

- HTTP API: `http://localhost:3032`
- WebSocket: `ws://localhost:3032/attack`

## HTTP 接口

### GET /attack/status

返回攻击状态与最近一次执行摘要。

```json
{
  "status": "idle",
  "recent_execution_summary": null,
  "recent_report_summary": null,
  "timestamp": "2026-03-31T08:00:00Z"
}
```

`status` 取值为 `idle`、`running`、`stopped`、`error`。

### POST /attack/start

请求体示例：

```json
{
  "config": {
    "instruction_type": "leak_dummy",
    "custom_args": []
  }
}
```

响应示例：

```json
{
  "status": "started",
  "timestamp": "2026-03-31T08:01:00Z",
  "message": "ITS attack started successfully",
  "instruction_type": "leak_dummy",
  "processor_arch": "intel_11_gen",
  "command": "bash /path/to/ITS_project/run_its_poc.sh leak_dummy"
}
```

### POST /attack/stop

停止当前攻击。

### POST /attack/reset

重置当前攻击状态与最近执行结果。

### GET /attack/results

保留的兼容接口，用于查看最近一次输出解析结果。

## WebSocket 事件流

客户端连接 `ws://localhost:3032/attack` 后，可接收以下主要事件：

- `phase_progress`
- `phase_start`
- `phase_complete`
- `report_file`
- `attack_complete`
- `error`

其中：

- 第一阶段固定为 `environment_build`
- 最后一阶段固定为 `report_generation`
- `report_file.format` 固定为 `markdown`
- `attack_complete.report` 是最终报告摘要对象

## 启动说明

推荐使用 `scripts/one_click_start.sh` 启动后端。
