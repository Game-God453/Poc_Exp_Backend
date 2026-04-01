# TransientFail Spectre API

该接入版后端用于验证 Spectre v1/v2/v4/v5（对应 PHT/BTB/STL/RSB）。
在平台注册中，同一套后端代码会以四个模块入口对外暴露（v1/v2/v4/v5）。

## HTTP 控制接口

### `POST /attack/start`
启动一次完整验证流程（环境构建 + 四个 Spectre 变体 + 报告生成）。

请求体示例：

```json
{
  "config": {
    "variants": ["v1"],
    "profile": "spectre_v1",
    "build_timeout_sec": 180,
    "case_timeout_sec": 120
  }
}
```

说明：
- `variants` 可选值：`v1`、`v2`、`v4`、`v5`
- 不传 `variants` 时默认执行全部四种

### `POST /attack/stop`
停止当前执行。

### `POST /attack/reset`
重置状态并清空最近报告。

### `GET /attack/status`
获取当前状态与最近报告摘要。

## WebSocket 事件流

### `WS /attack`
后端会持续推送阶段事件，包括：

- `phase_start`
- `phase_progress`
- `phase_complete`
- `log`
- `error`
- `report_file`
- `attack_complete`

## 阶段定义

1. `environment_build`
2. `spectre_v1`
3. `spectre_v2`
4. `spectre_v4`
5. `spectre_v5`
6. `report_generation`

最后阶段固定顺序：先 `report_file`（markdown），再 `attack_complete`。
