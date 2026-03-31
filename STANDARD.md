# Unified Platform 文档路由标准

本文档只做一件事：告诉不同角色应该看哪些文档。

## 1. 角色与文档映射

1. 网站前端开发者
   - 必看：`FRONTEND_API.md`
   - 不看：`MODULE_INTEGRATION.md`（这是模块后端接入规范）
2. POC/EXP 模块开发者
   - 必看：`POC_EXP_HANDOFF.md`、`MODULE_INTEGRATION.md`
   - 不看：`FRONTEND_API.md`（这是网站前端调用平台接口文档）
3. 平台维护者
   - 必看：`README.md`、`FRONTEND_API.md`、`MODULE_INTEGRATION.md`

## 2. 强制边界

1. 网站前端只能调用平台后端接口，不直接调用模块内部接口。
2. 模块后端必须严格按 `MODULE_INTEGRATION.md` 实现，不做兼容分支。
3. 报告结束阶段顺序固定：
   - 先 `report_file`（markdown）
   - 后 `attack_complete`

## 3. 对外发包建议

当你把项目发给 POC/EXP 同学时，直接附一句：

“你只需要按 `POC_EXP_HANDOFF.md` 和 `MODULE_INTEGRATION.md` 改造模块，其他文档先不要看。”
