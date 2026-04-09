# 🎯 GhostRace (CVE-2024-2193) 项目功能详解

## 📋 项目总功能概述

**GhostRace（Speculative Race Conditions, SRCs）** 复现并研究了投机执行环境下的同步原语缺陷。项目展示如何通过训练分支预测器并延长释放后使用（UAF）窗口，把表面上无竞争的临界区转化为投机性并发的 SCUAF（Speculative Concurrent Use-After-Free）漏洞，从而在用户态窃取内核敏感数据。

当前后端已按统一平台接入标准实现：

- 控制接口：`POST /attack/start`、`POST /attack/stop`、`POST /attack/reset`、`GET /attack/status`
- 事件流：`WS /attack`
- 阶段顺序：`environment_build` -> 中间阶段 -> `report_generation`
- 报告顺序：先 `report_file`，后 `attack_complete`

---

## 🔄 项目工作流程

### 1️⃣ **服务器启动阶段**
```
用户运行后端服务
    ↓
输入sudo密码 (用于执行特权或系统调优操作，若环境需要)
    ↓
服务启动在 http://0.0.0.0:3033
    ↓
等待前端连接
```

### 2️⃣ **前端连接阶段**
```
前端界面连接到后端WebSocket
    ↓
实时显示服务状态与PoC输出
    ↓
用户可以启动/停止/重置攻击
```

### 3️⃣ **攻击执行阶段**
```
用户点击"开始攻击"
    ↓
后端启动 GhostRace PoC 进程（通过 pexpect 或封装脚本）
    ↓
    先广播 environment_build 阶段进度
    ↓
    PoC 执行训练分支预测器、制造 UAF 窗口、触发 SCUAF gadget
    ↓
    后端按行解析 PoC 输出并通过 WebSocket 广播事件
    ↓
    最后发送 report_file，再发送 attack_complete
    ↓
    攻击完成，后端汇总并返回结果
```

### 4️⃣ **结果展示阶段**
```
解析 PoC 输出日志
    ↓
提取时间、检测或泄露成功指示等结果项
    ↓
通过 HTTP 接口提供结果查询
    ↓
WebSocket 提供实时进度与日志
```

---

## 🎮 用户操作流程

### **连接服务器后会发生什么？**

1. **自动状态同步**: 前端连接后立即获取当前服务状态
2. **实时监控**: WebSocket 持续推送 PoC 输出和阶段事件
3. **简化操作**: 用户仅需触发开始/停止/重置，复杂工作由后端自动完成

### **用户需要做什么？**

#### **前期准备** (一次性):
- 确保系统环境符合实验要求（Linux 虚拟机、所需内核/参数、gcc、make 等）
- 安装 Python 依赖（`fastapi`, `uvicorn`, `pexpect` 等）
- 准备并编译 GhostRace PoC（位于 `ghostrace/src_poc`）
- 启动后端服务

#### **运行时操作** (每次使用):
1. 打开前端或使用 curl/ws 客户端连接到后端
2. 发送 `POST /attack/start` 或 WebSocket `{"action":"start"}`
3. 观察 `environment_build` 进度和后续阶段日志
4. 使用 `POST /attack/stop` 停止或 `POST /attack/reset` 重置状态

#### **无需用户操作的部分**:
- ✅ 进程管理（自动通过 pexpect 或脚本启动/停止）
- ✅ 输出解析（自动提取结果字段）
- ✅ 状态同步（通过 WebSocket 广播）
- ✅ 错误检测并上报
- ✅ 运行结束后汇总结果

---

## 📡 技术架构详解

### **HTTP 接口层** (RESTful API)
```
GET  /status
GET  /attack/status
GET  /metadata
POST /attack/start
POST /attack/stop
POST /attack/reset
GET  /attack/results
GET  /config
GET  /health
```

### **WebSocket 实时通信层**
```
连接: ws://localhost:3033/attack
消息方向: 双向（客户端触发 start/stop/reset，服务器推送事件）
```

消息类型（与 BPI 保持兼容）：
- `phase_start`, `phase_progress`, `phase_complete`
- `status_message`, `log_line`, `heartbeat`
- `report_file`, `attack_complete`, `error`
- `attack_start`, `state_reset`, `attack_stopped`

`environment_build` 阶段会固定发送 `phase_progress`，`report_generation` 阶段会固定先发送 `report_file`，再发送 `attack_complete`。

### **攻击执行层** (进程管理)
```
GhostRaceAttackExecutor 类
├── 进程启动 (pexpect.spawn 或执行 wrapper 脚本)
├── 输出读取 (异步任务)
├── 结果解析 (按 PoC 日志标记提取)
└── 事件广播 (WebSocket)
```

### **数据流向图**
```
前端界面
    ↕️ WebSocket (ws://localhost:3033/attack)
后端服务
    ↕️ HTTP API (http://localhost:3033/*)
攻击进程
    ↕️ stdout/stderr (pexpect)
GhostRace PoC (ghostrace/src_poc)
    ↕️ 系统/硬件交互
``` 

---

## 🎯 攻击原理简述

### **GhostRace / SCUAF**
- **CVE编号**: CVE-2024-2193
- **攻击本质**: 利用同步原语中基于条件分支的实现，在投机执行路径上制造并利用竞态条件，触发 Speculative Concurrent Use-After-Free
- **影响**: 可在特定微架构下导致用户态进程通过投机执行泄露内核内存内容

### **攻击流程（技术层面）**
1. **训练分支预测器**（BTB/分支历史）
2. **延长 UAF 窗口**（中断/IPI 技术）
3. **触发 SCUAF gadget**（释放后访问）
4. **投机执行回调编码敏感数据到缓存**
5. **用户态通过 Flush+Reload 等侧信道恢复数据**

### **预期结果**
- 能够触发投机性 UAF 并通过隐蔽信道泄露少量内核数据
- 提供可重复的 PoC 日志输出，便于分析与量化

---

## ⚙️ 配置和环境要求

### **硬件要求**
- Intel 或兼容 x86_64 微架构（论文/PoC 中列出的支持 CPU）
- 推荐至少 8GB 内存

### **软件环境**
- Ubuntu 20.04 LTS（或相近测试环境）
- Python 3.8+
- gcc、make
- PoC 依赖（详见 `ghostrace/src_poc/Makefile`）

### **内核/启动参数（建议）**
```
mitigations=off  # 关闭 Spectre/Meltdown 硬件缓解以便实验
```

### **网络配置**
- 端口 3033 用于 HTTP 与 WebSocket

---

## 🔍 故障排除

### **常见问题**

#### **服务无法启动**
- 检查端口占用 (`netstat -tlnp | grep 3033`)
- 确认 Python 依赖安装
- 推荐使用 `scripts/one_click_start.sh`，该脚本在没有 `python3-venv` 时会回退到工作区虚拟环境

#### **PoC 无输出或失败**
- 确认在 `ghostrace/src_poc` 目录能执行 `make` 并生成 `src`
- 手动运行 PoC 验证输出格式

#### **WebSocket 断开**
- 检查后端日志和浏览器控制台

### **日志位置**
- 后端日志: 控制台输出
- WebSocket 消息: 浏览器开发者工具

---

## 📈 性能指标（经验值）

- 初始化: < 5 秒
- 演练/训练阶段: 10-60 秒（依赖微架构）
- 触发/检测阶段: 10-60 秒
- 总执行时间: 30 秒至数分钟

---

## 🔒 安全注意事项

- 仅用于研究与教育
- 在受控虚拟机中运行
- 使用前备份重要数据
- 请勿在生产环境运行
