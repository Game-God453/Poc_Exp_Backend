# BPI 项目功能说明

## 项目目标

BPI（Branch Privilege Injection）模块用于在统一平台中演示和记录分支预测相关的攻击流程，并向前端提供标准化的状态、阶段和报告事件。

## 核心能力

- 通过 HTTP 接口控制攻击启动、停止和重置。
- 通过 WebSocket `/attack` 实时推送阶段进度和运行输出。
- 按统一平台要求输出 `report_file` 和 `attack_complete` 事件。
- 提供最近一次执行摘要和报告摘要，供平台展示。

## 标准流程

1. 启动后端服务。
2. 前端或测试客户端调用 `POST /attack/start`。
3. 后端启动 PoC 并通过 WebSocket 广播阶段事件。
4. 进入 `report_generation` 阶段后先发送 `report_file`，再发送 `attack_complete`。
5. 平台通过 `GET /attack/status` 或 `GET /attack/results` 查询结果。

## 阶段说明

第一阶段固定为 `environment_build`，用于描述环境准备与依赖构建过程。

最后阶段固定为 `report_generation`，用于生成 Markdown 报告并发送最终完成信号。

中间阶段可根据 PoC 实际输出定义，例如：

- `attack_preparation`
- `training`
- `injection`
- `detection`

## 状态说明

`GET /attack/status` 的 `status` 字段含义：

- `idle`：当前没有运行中的攻击。
- `running`：攻击正在执行。
- `stopped`：攻击已停止。
- `error`：攻击过程中发生错误。

## 结果说明

执行结束后，后端会提供：

- 最近一次执行摘要
- 最近一次报告摘要
- 结构化结果或原始输出预览

## 依赖与环境

- Python 3
- FastAPI
- pexpect
- uvicorn
- 需要 sudo 权限执行 PoC

## 参考文档

- [API.md](API.md)
- [启动文档.md](启动文档.md)
- [module_spec.json](module_spec.json)