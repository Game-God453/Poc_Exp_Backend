# BPI 运行记录

## 目标

按 `MODULE_INTEGRATION.md` 和 `POC_EXP_HANDOFF.md` 的要求，实际运行 BPI 后端与 PoC，并记录所有输入输出。

## 运行前检查

- `module_spec.json` 已存在，且包含：
  - `module = BPI_project`
  - `platforms = ["linux"]`
  - `event_stream.path = "/attack"`
  - `event_stream.protocol = "websocket"`
  - `sudo.required = true`
- `API.md`、`启动文档.md`、`PROJECT_FUNCTIONALITY_EXPLANATION.md` 已按统一平台口径整理。

## 实际执行步骤与输出

### 1. 启动服务

输入：

```bash
cd /media/yc/Data/back/Poc_Exp_Backend/unified_platform/program/BPI_project && bash scripts/one_click_start.sh
```

输出摘要：

```text
[WARN] python3-venv is unavailable; using workspace venv: /media/yc/Data/back/Poc_Exp_Backend/unified_platform/program/BPI_project/../../../../.venv/bin/python
```

服务随后成功启动在 `127.0.0.1:3031`。

### 2. 验证服务状态

输入：

```bash
python3 - <<'PY'
import urllib.request
for path in ['/attack/status', '/health']:
    with urllib.request.urlopen('http://127.0.0.1:3031' + path, timeout=5) as resp:
        print(path, resp.status)
        print(resp.read().decode())
PY
```

输出：

```text
/attack/status 200
{"status":"idle","recent_execution_summary":null,"recent_report_summary":null,"timestamp":"2026-04-03T00:59:52.004680Z"}
/health 200
{"healthy":true,"timestamp":"2026-04-03T00:59:52.005497Z"}
```

### 3. 启动攻击

输入：

```bash
python3 - <<'PY'
import urllib.request
req = urllib.request.Request('http://127.0.0.1:3031/attack/start', method='POST')
with urllib.request.urlopen(req, timeout=10) as resp:
    print('STATUS', resp.status)
    print(resp.read().decode())
PY
```

输出：

```text
STATUS 200
{"status":"started","timestamp":"2026-04-03T01:00:02.621161Z","message":"BPI attack started successfully","instruction_type":"all","processor_arch":"tigerlake"}
```

### 4. 轮询状态

输入：

```bash
python3 - <<'PY'
import time, urllib.request
base = 'http://127.0.0.1:3031'
for i in range(4):
    time.sleep(2)
    with urllib.request.urlopen(base + '/attack/status', timeout=5) as resp:
        print(f'POLL {i+1} {resp.status}')
        print(resp.read().decode())
PY
```

输出（节选）：

```text
POLL 1 200
{"status":"running","recent_execution_summary":{"status":"running","started_at":"2026-04-03T01:00:01Z","finished_at":null,"summary":"BPI attack started","total_time_seconds":0},"recent_report_summary":null,"timestamp":"2026-04-03T01:00:04.800180Z"}
POLL 2 200
{"status":"running", ...}
POLL 3 200
{"status":"running", ...}
POLL 4 200
{"status":"running", ...}
```

### 5. 查看结构化结果

输入：

```bash
python3 - <<'PY'
import urllib.request
with urllib.request.urlopen('http://127.0.0.1:3031/attack/results', timeout=5) as resp:
    print(resp.status)
    print(resp.read().decode())
PY
```

输出：

```text
200
{"status":"no_results","total_time_seconds":0,"phase_times":{},"instruction_results":{},"timestamp":"2026-04-03T01:01:00.915138Z"}
```

### 6. 观察后台日志与进程

后台服务日志显示攻击已经进入 `run_bpi_poc.sh`，并完成了 `kmod_ap` 的编译阶段。

进程树显示：

```text
yc   ... uvicorn main:app --host 0.0.0.0 --port 3031
root ... sudo -i -u yc -n bash /media/yc/Data/back/Poc_Exp_Backend/unified_platform/program/BPI_project/run_bpi_poc.sh
yc   ... bash /media/yc/Data/back/Poc_Exp_Backend/unified_platform/program/BPI_project/run_bpi_poc.sh
root ... sudo insmod ap.ko
```

这说明当前阻塞点在 `run_bpi_poc.sh` 内部的 `sudo insmod ap.ko`。

## 当前结论

### 满足的部分

- `GET /attack/status` 可用。
- `POST /attack/start` 可用。
- `GET /health` 可用。
- 后端能进入统一平台要求的运行状态管理。

### 未完成的部分

- 未观察到 `report_file` 事件。
- 未观察到 `attack_complete` 事件。
- 未观察到最终 `recent_report_summary`。
- PoC 运行卡在 `sudo insmod ap.ko`，未进入完整攻击/报告收尾阶段。

### 是否满足两个 md 文档要求

结论：**不完全满足**。

原因：

1. 平台接口层已经对齐，`/attack/status` 与 `/attack/start` 的行为符合要求。
2. 但本次实际运行没有完成到最后的 `report_generation` 和 `attack_complete`，也就没有验证完整的报告产出顺序。
3. 当前阻塞点是 `run_bpi_poc.sh` 中的交互式 `sudo insmod ap.ko`，它没有在这次 run 中自动完成。

## 备注

如果后续要把这次 run 跑完整，需要先解决 `run_bpi_poc.sh` 的非交互提权问题，再重新执行一次完整流程。

## 第二次运行记录（修正脚本后）

### 修正内容

- 修正了 `run_bpi_poc.sh` 中错误的 `sudo insmod  -i -u yc -n ap.ko` 调用，改为统一的非交互提权封装。
- 将 PoC 启动路径从旧的 `/home/yc/cve/BPI_project/...` 改为仓库内的实际路径。
- 统一所有需要提权的命令为可读取 `BPI_SUDO_PWD` 的非交互模式。

### 再次执行结果

服务重新启动后，执行：

```bash
python3 - <<'PY'
import urllib.request
req = urllib.request.Request('http://127.0.0.1:3031/attack/start', method='POST')
with urllib.request.urlopen(req, timeout=10) as resp:
    print(resp.status)
    print(resp.read().decode())
PY
```

返回：

```text
200
{"status":"started","timestamp":"2026-04-03T01:11:02.815969Z","message":"BPI attack started successfully","instruction_type":"all","processor_arch":"tigerlake"}
```

随后轮询状态得到：

```text
{"status":"stopped","recent_execution_summary":{"status":"stopped","started_at":"2026-04-03T01:11:01Z","finished_at":"2026-04-03T01:11:04Z","summary":"BPI attack finished","total_time_seconds":0,"phase_times":{}},"recent_report_summary":{"report_id":"bpi-1775149864","success":false,"summary":"自动生成检测报告","finished_at":"2026-04-03T01:11:04Z"},"timestamp":"2026-04-03T01:11:07.984882Z"}
```

`GET /attack/results` 仍返回：

```text
{"status":"no_results","total_time_seconds":0,"phase_times":{},"instruction_results":{},"timestamp":"2026-04-03T01:11:42.946038Z"}
```

### 这次运行的结论

- BPI 后端服务可启动。
- `POST /attack/start` 可触发一次完整的运行收尾。
- 改修后的脚本不再卡在 `sudo insmod`。
- 但结果接口仍然没有结构化结果，`recent_report_summary.success=false`。
- 因此，这次运行比前一次更接近文档要求，但仍不能确认已经完全满足两个 md 文档的全部要求。