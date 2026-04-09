# 项目功能说明（RetBleed）

本项目复现并验证 Retbleed（CVE-2022-29900 / CVE-2022-29901）漏洞的 PoC 流程。核心功能：

- 提供 HTTP 与 WebSocket 接口以启动、停止、重置 PoC，并返回实时输出与解析结果；
- 按 RetBleed 验证流程准备大页内存、编译并加载内核模块、运行用户态 PoC（`cp_bti`），并通过 Flush+Reload 侧信道检测泄露；
- 将 PoC 的阶段事件、关键日志行与最终结果以结构化 JSON 返回或通过 WebSocket 推送；
- 与 GhostRace 的 API/交互方式一致，便于前端或自动化脚本复用。

更多技术细节参见 `RetBleed_Report.md`。
