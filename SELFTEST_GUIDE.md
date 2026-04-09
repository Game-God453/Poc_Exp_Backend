# 模块自测程序使用说明

本文档面向 POC/EXP 模块开发者，介绍如何使用平台提供的自测程序验证模块是否可正确接入。

自测程序路径：

- `unified_platform/tools/module_selftest.py`

## 1. 自测目标

自测不仅检查“文件是否齐全”，还会模拟一遍核心流程：

1. 自动发现可自测模块
2. 启动模块后端
3. 模拟前端调用 `start/status/stop/reset`
4. 连接 `WS /attack` 读取事件流
5. 校验报告阶段顺序：`report_file` -> `attack_complete`
6. 生成 Markdown 自测报告，便于定位问题

## 2. 运行方式

在仓库根目录执行：

```bash
python3 unified_platform/tools/module_selftest.py
```

运行后会列出可自测模块，输入序号即可开始。

也可以直接指定模块（`module` 为 `unified_platform/program/<module>` 的目录名）：

```bash
python3 unified_platform/tools/module_selftest.py --module spectre_v1
```

可选参数：

- `--max-wait-sec 180`：等待 `attack_complete` 的最长时间（秒）

## 3. 自测结果与报告

终端会输出每个检查项的 `PASS/FAIL`。

报告输出目录：

- `unified_platform/selftest_reports/`

报告包含：

1. 检查项结果（依赖安装、后端启动、WS 连接、控制接口、事件顺序）
2. WS 事件统计与样例
3. 关键 HTTP 返回
4. 后端输出样例

## 4. 常见失败定位

1. `missing module_spec.json` / `missing API.md`
   - 模块目录结构不完整，按 `MODULE_INTEGRATION.md` 补齐必需文件。
2. `backend_start` 失败
   - 后端入口文件不符合规范（例如缺 `api_server/main.py`），或依赖安装失败。
3. `ws_connect_attack` 失败
   - 模块未实现 `WS /attack`，或 URL/端口不一致。
4. `ws_report_order` 失败
   - 未按规范先发 `report_file(markdown)` 再发 `attack_complete`。

## 5. 注意事项

1. 自测会在 `unified_platform/.selftest_venvs/` 创建独立虚拟环境。
2. 自测报告目录和自测 venv 已加入 `.gitignore`，不会被误提交。
3. 自测通过表示“接入流程贯通”；漏洞实验本身结果仍需模块开发者自行解释。
