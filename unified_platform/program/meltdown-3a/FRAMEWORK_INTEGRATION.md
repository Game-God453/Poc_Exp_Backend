# regcheck-main 接入 unified_platform 说明

本说明确保你不修改 `Poc_Exp_Backend-main` 框架代码，只通过模块目录与注册表配置完成接入。

## 1. 模块放置位置

把整个 `regcheck-main` 目录放到：

- `Poc_Exp_Backend-main/unified_platform/program/regcheck-main`

说明：
- 这里是框架文档要求的唯一模块目录位置：`unified_platform/program/<module_name>/`
- 由于你的 PoC 依赖 `regcheck-main` 根下多个子目录（`regcheck`、`pocs`、`kaslr-break` 等），必须整体放入，不能只放 `meltdown3a-backend`。

## 2. 需要具备的标准文件（已在本仓库补齐）

在 `regcheck-main` 根目录已提供：

- `module_spec.json`
- `API.md`
- `scripts/one_click_start.sh`
- `requirements.txt`

这四项满足 `MODULE_INTEGRATION.md` 的强制要求。

## 3. 注册表接入（不改框架代码，只改配置）

将 `unified_platform_registry_entry.json` 里的 `meltdown3a_regcheck` 条目，合并到：

- `Poc_Exp_Backend-main/unified_platform/module_registry.json`

注意：
- 该步骤是模块配置接入，不是改框架逻辑代码。
- `source_dir` 必须保持 `regcheck-main`（只写目录名，不带分隔符）。

## 4. 启动与控制接口

后端统一接口：

- `POST /attack/start`
- `POST /attack/stop`
- `POST /attack/reset`
- `GET /attack/status`
- `WS /attack`

HTTP 启动请求已兼容两种写法：

```json
{
  "profile": "regcheck_scan",
  "config": {}
}
```

```json
{
  "config": {
    "profile": "regcheck_scan"
  }
}
```

## 5. 关键兼容点

- 第一阶段固定 `environment_build`
- 最后阶段固定 `report_generation`
- 结束顺序固定：先 `report_file`（markdown 内容），后 `attack_complete`

## 6. 可选 profile

- `regcheck_scan`
- `poc_rdpmc`
- `poc_rdfsbase`
- `poc_rdgsbase`
- `poc_rdtsc`
- `kaslr_break`
- `spectre_counterleak`
- `zigzagger_bypass`

你可以通过 `default_payload.config.profile` 选择默认执行项。
