# VMScape Project API

本文档为 `unified_platform` 接入版 VMScape 后端接口说明。

## HTTP 控制接口

### 1. `POST /attack/start`
启动攻击任务。

请求体示例：

```json
{
  "config": {}
}
```

响应示例：

```json
{
  "status": "running",
  "message": "Attack execution task launched",
  "timestamp": "2026-04-01T03:00:00Z"
}
```

### 2. `POST /attack/stop`
停止攻击任务并清理残留进程。

### 3. `POST /attack/reset`
重置状态并清空最近一次报告。

### 4. `GET /attack/status`
获取当前状态。

响应示例：

```json
{
  "status": "idle",
  "timestamp": "2026-04-01T03:00:00Z",
  "message": "VMScape attack service ready",
  "version": "2.0.0",
  "report": {}
}
```

## WebSocket 事件流

### `WS /attack`

攻击运行过程通过该 WS 实时推送事件。保持了 VMScape 原有的核心事件语义，包括：

- `phase_start`
- `phase_progress`
- `phase_complete`
- `discovery`
- `qemu_object_found`
- `secret_object_found`
- `secret_leaked`
- `heartbeat`
- `error`

## 报告与完成信号

最后阶段固定顺序：

1. 推送 `report_file`（`report_file.format = markdown`）
2. 推送 `attack_complete`

其中 `report_file.report_file.content` 为完整 markdown 文本，供平台转发到前端渲染。
