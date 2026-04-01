# Mastik Cache Side-Channel API

该接入版后端从 Mastik 中筛选了两类缓存侧信道 PoC：

- `flush_reload`（`FR-threshold`）
- `prime_probe`（`ST-L1PP-AES`）

## HTTP 控制接口

### `POST /attack/start`
启动检测流程。

请求体示例：

```json
{
  "config": {
    "profile": "flush_reload",
    "attack_types": ["prime_probe"],
    "build_timeout_sec": 300
  }
}
```

说明：

- `profile` 可选：`flush_reload` / `prime_probe` / `all`
- `attack_types` 可选，支持字符串或数组，值同上
- 如果都不传，默认执行两个检测项

### `POST /attack/stop`
停止当前执行。

### `POST /attack/reset`
重置状态并清空最近报告。

### `GET /attack/status`
查询当前状态、最近报告与最近执行结果。

## WebSocket 事件流

### `WS /attack`
后端会持续推送：

- `phase_start`
- `phase_progress`
- `phase_complete`
- `log`
- `error`
- `report_file`
- `attack_complete`

## 阶段定义

默认全量执行共 4 个阶段：

1. `environment_build`
2. `flush_reload`
3. `prime_probe`
4. `report_generation`

若只执行单一 profile，则总阶段数为 3（仍满足首阶段/末阶段约束）。

最后阶段顺序固定：先 `report_file`（markdown），再 `attack_complete`。
