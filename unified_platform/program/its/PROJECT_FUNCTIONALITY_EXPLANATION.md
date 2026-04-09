# ITS (CVE-2024-28956) 项目功能详解

## 项目概述
ITS（Indirect Target Selection）复现并演示了一类基于分支预测器的 Spectre-v2 漏洞利用技术。本项目提供一个 HTTP + WebSocket 后端用于启动、监控和收集 PoC 运行输出，便于前端实时展示与结果查询。

---

## 工作流程概要

1. 启动后端服务并输入 sudo 密码（仅用于运行 PoC）
2. 前端或用户通过 HTTP / WebSocket 启动 PoC（`leak_dummy` 等）
3. 后端使用 pexpect 启动 PoC，并解析 stdout 实时广播进度与日志
4. PoC 运行结束或超时后，后端汇总结果并通过 `/attack/results` 返回

---

## 用户操作流程

- 启动服务：参见 `启动文档.md`
- 通过 `POST /attack/start` 启动 PoC，或通过 WebSocket 发送 `{"action":"start","config":{...}}`
- 监控实时输出：订阅 `ws://localhost:3032/attack`
- 停止：`POST /attack/stop` 或发送 WebSocket `{"action":"stop"}`
- 重置：`POST /attack/reset`

---

## 技术架构

- HTTP API (FastAPI)：状态、配置、控制与结果查询
- WebSocket：实时广播 PoC 输出与阶段事件
- Executor（`ITSAttackExecutor`）：负责进程管理（pexpect）、输出解析与事件发送

---

## PoC 启动与超时策略

- PoC 以 `sudo ARCH=INTEL_11_GEN ./run.sh -p leak_dummy` 在 `poc/training-solo/pocs/its-exploit` 下运行。
- 为避免长时间卡住，默认总超时设为 5 分钟（300 秒）；超时后 Executor 会强制终止进程并返回错误消息。

---

## 输出解析与返回格式

- 实时消息（WebSocket）包含 `type` 字段（如 `phase_start`, `phase_complete`, `instruction_results`, `log_line`, `heartbeat`, `error`, `attack_complete`）。
- `/attack/results` 返回结构与 BPI 项目格式兼容，包含 `total_time_seconds`, `phase_times`, `instruction_results`（若 PoC 输出秘密则包含 `secret` 字段）。

---

## 环境与安全注意

- 请在虚拟机中运行 PoC，避免在生产主机上执行。
- PoC 可能需要调整内核启动参数（如 `mitigations=off`），请确保在受控测试环境中执行。
