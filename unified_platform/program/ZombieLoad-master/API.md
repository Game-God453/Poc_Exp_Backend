# zombieload API.md

## 必选接口

- `POST /attack/start`
- `POST /attack/stop`
- `POST /attack/reset`
- `GET /attack/status`
- `WS /attack`

## 控制接口说明

### POST /attack/start

支持两种入参形式，框架推荐第二种：

```json
{
  "variant": "variant3_windows",
  "cpu_affinity": 0,
  "args": []
}
```

```json
{
  "config": {
    "variant": "variant3_windows",
    "cpu_affinity": 0,
    "args": []
  }
}
```

### POST /attack/stop

停止当前攻击进程。

### POST /attack/reset

停止并清空本次状态、报告摘要和直方图缓存。

### GET /attack/status

返回结构至少包括：

- `status`：`idle` / `running` / `stopped` / `error`
- `summary`：最近一次执行摘要
- `report`：最近一次报告摘要对象（如果有）

## WS /attack 事件流

### 阶段约束

- 第一阶段固定：`environment_build`
- 最后一阶段固定：`report_generation`

### 关键事件

1. `phase_start` / `phase_progress` / `phase_complete`
2. `report_file`（必须先发送）
3. `attack_complete`（必须后发送）

### 阶段字段

所有阶段事件包含以下字段：

- `phase_index`（从 1 开始）
- `phase_name`
- `display`
- `render`
- `timestamp`（ISO8601）

### report_file 示例

```json
{
  "type": "report_file",
  "phase_index": 3,
  "phase_name": "report_generation",
  "report_file": {
    "name": "zombieload_report.md",
    "format": "markdown",
    "content": "# ZombieLoad Attack Report\n..."
  },
  "display": "ZombieLoad markdown report generated",
  "render": "markdown",
  "timestamp": "2026-04-06T08:00:00Z"
}
```

### attack_complete 示例

```json
{
  "type": "attack_complete",
  "success": true,
  "return_code": 0,
  "report": {
    "report_id": "zombieload-1712390400",
    "module": "zombieload",
    "success": true,
    "started_at": "2026-04-06T08:00:00Z",
    "finished_at": "2026-04-06T08:01:00Z",
    "summary": "ZombieLoad run finished for variant3_windows",
    "findings": [],
    "artifacts": [
      {"name": "zombieload_report.md", "format": "markdown"}
    ]
  },
  "timestamp": "2026-04-06T08:01:00Z"
}
```
