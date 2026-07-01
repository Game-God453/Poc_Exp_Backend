# inspectre

Native BHI / Inspectre 模块。

## 说明

当前实际源码目录已使用：

- `poc/experiments/native-bhi/src/run.sh`

也就是说，模块入口是 [poc](poc) 目录下的 native-bhi 实验脚本；它会先构建再执行 Inspectre 的 native-bhi PoC。

## 推荐启动方式

- `probe`：对应 `sudo ./run.sh -p`
- `test_rate`：对应 `sudo ./run.sh test_rate`
- `leak_shadow`：对应 `sudo ./run.sh leak_shadow -s '!'`

## 端点

- POST /attack/start：启动攻击流程
- POST /attack/stop：停止攻击流程
- POST /attack/reset：重置状态
- GET /attack/status：查询当前状态
- WS /attack：接收阶段事件
