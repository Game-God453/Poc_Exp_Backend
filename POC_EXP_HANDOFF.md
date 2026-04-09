# 发给 POC/EXP 开发同学的文档指引

本文档用于你把 `unified_platform` 打包发给模块开发同学时，告诉他们该看什么、不该看什么。

## 你是谁

如果你是“写 POC/EXP 后端程序的人”，你属于**模块开发者角色**。

## 必看文档（按顺序）

1. `SELFTEST_GUIDE.md`  
   自测程序的运行与报告解读，先跑通再改细节。
2. `MODULE_INTEGRATION.md`  
   接入标准主文档，包含接口、事件流、报告阶段、目录和文件要求。
3. `templates/module_template/`  
   模板目录，直接对照补齐你自己的模块结构与文档。
4. `module_registry.json`  
   按 `MODULE_INTEGRATION.md` 要求填写本模块注册信息。

## 不要看 / 不要按它开发

1. `FRONTEND_API.md`  
   这是网站前端对接平台后端的文档，不是模块后端实现规范。
2. `README.md` 里的网站前端调用流程  
   这是平台使用方（网站前端/平台维护者）流程，不是模块后端接口定义来源。

## 你必须实现的最小能力

1. 固定控制接口（HTTP）
   - `POST /attack/start`
   - `POST /attack/stop`
   - `POST /attack/reset`
   - `GET /attack/status`
2. 固定事件流（WebSocket）
   - `WS /attack`
3. 固定报告阶段顺序
   - 先发 `report_file`（markdown 内容）
   - 再发 `attack_complete`（完成信号）

## 提交前自检

1. 模块目录在 `unified_platform/program/<module_name>/`
2. `module_spec.json`、`API.md`、`scripts/one_click_start.sh`、requirements 文件齐全
3. 能通过平台校验接口：`GET /api/v1/registry/validate`

## 一句话原则

模块开发同学只需要兼容 `MODULE_INTEGRATION.md`；  
平台不会为模块做协议兼容，接口和事件流必须严格按标准实现。
