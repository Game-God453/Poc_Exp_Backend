# ZombieLoad 接入 unified_platform 说明

只改 ZombieLoad，不改 unified_platform 框架代码逻辑。

## 1. 放置目录

将当前模块目录放到：

- `Poc_Exp_Backend-main/unified_platform/program/zombieload`

也就是把本仓库内容（至少以下文件）放进去：

- `module_spec.json`
- `API.md`
- `scripts/one_click_start.sh`
- `api_server/`（包含 `main.py` 与 `requirements.txt`）
- `attacker/` 与 `victim/`（PoC依赖文件）

## 2. 注册表条目

在平台的 `unified_platform/module_registry.json` 增加条目。

可直接参考本仓库的：

- `framework_registry_entry.json`

该条目已经按标准固定为：

- 控制接口：
  - `POST /attack/start`
  - `POST /attack/stop`
  - `POST /attack/reset`
  - `GET /attack/status`
- 事件流：`ws://127.0.0.1:4047/attack`

## 3. 自检

在 unified_platform 目录启动平台后，校验：

- `GET /api/v1/registry/validate`

若 zombieload 条目显示 `valid: true`，说明已符合接入标准。

## 4. 说明

- 本改造未修改 unified_platform 框架代码。
- 改造点全部在 ZombieLoad 目录内。
