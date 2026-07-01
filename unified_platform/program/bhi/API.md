# bhi

Branch History Injection / Spectre-BHB 模块。

## 说明

该模块的 PoC 目录位于 `poc/`，其中：

- `poc/pocs/inter_mode`：inter_mode 攻击流程
- `poc/pocs/intra_mode`：intra_mode 攻击流程

顶层 `poc/run.sh` 会根据参数分发到对应目录，并在执行前完成编译与脚本权限处理。

## 端点

- POST /attack/start：启动攻击流程
- POST /attack/stop：停止攻击流程
- POST /attack/reset：重置状态
- GET /attack/status：查询当前状态
- WS /attack：接收阶段事件
