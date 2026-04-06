# Meltdown PoC Attack API 完整文档

> 说明：下面的实现文档已按统一平台接入口径更新。对接 `Poc_Exp_Backend-main` 时，请以根目录 `API.md` 和 `module_spec.json` 为准，控制接口使用 `/attack/status`、`/attack/start`、`/attack/stop`、`/attack/reset`，事件流使用 `WS /attack`。

## 服务地址

- **HTTP Base URL**: `http://localhost:3030`
- **WebSocket URL**: `ws://localhost:3030/attack`
- **默认端口**: `3030`

---

## HTTP REST API

### 1. GET /status

**功能**: 获取服务及当前演示的运行状态

**请求**:
```bash
curl http://localhost:3030/status
```

**响应**:
```json
{
  "status": "idle",
  "demo": null,
  "pid": null,
  "timestamp": "2026-03-23T15:30:00Z"
}
```

或运行中：
```json
{
  "status": "running",
  "demo": "kaslr",
  "pid": 1234,
  "timestamp": "2026-03-23T15:30:15Z"
}
```

**状态值**:
- `idle` - 服务就绪，无演示运行
- `running` - 演示正在执行中

---

### 2. GET /metadata

**功能**: 获取宿主机/容器系统信息

**请求**:
```bash
curl http://localhost:3030/metadata
```

**响应**:
```json
{
  "platform": "Linux",
  "architecture": "x86_64",
  "processor_count": 4,
  "hostname": "container-id",
  "kernel_version": "6.6.87-microsoft-standard"
}
```

---

### 3. POST /attack/start

**功能**: 启动一个 Meltdown PoC 演示

**请求**:
```bash
curl -X POST http://localhost:3030/attack/start \
  -H "Content-Type: application/json" \
  -d '{"demo": "kaslr", "args": []}'
```

**请求体**:
```json
{
  "demo": "kaslr",
  "args": ["--optional", "--params"]
}
```

| 字段 | 类型 | 必需 | 说明 |
|------|------|------|------|
| `demo` | string | ✅ | 演示名称（见下表） |
| `args` | array | ❌ | 传递给演示的命令行参数 |

**支持的演示**:

| 演示名 | 参数 | 说明 |
|--------|------|------|
| `test` | 无 | 基础测试：逐字节读取内存中的秘密字符串 |
| `kaslr` | 无 | ASLR 绕过：扫描并识别内核直接物理映射偏移 |
| `reliability` | `--fast` 快速模式<br>`--iterations=N` 自定义次数 | 测试漏洞可靠性：执行 N 次内存读取，统计成功率 |
| `secret` | `--duration=10` 运行秒数 | 泄露秘密：随机选择秘密字符串，保持在缓存中 |
| `physical_reader` | 无 | 物理内存读取：直接读取物理内存地址 |
| `memory_filler` | 无 | 内存填充：填充内存以增加攻击成功概率 |
| `memdump` | 无 | 内存转储：将内存内容转储到标准输出 |

**请求示例**:

```bash
# 基础测试（无参数）
curl -X POST http://localhost:3030/attack/start \
  -H "Content-Type: application/json" \
  -d '{"demo": "test"}'

# ASLR 绕过
curl -X POST http://localhost:3030/attack/start \
  -H "Content-Type: application/json" \
  -d '{"demo": "kaslr"}'

# Reliability 快速模式
curl -X POST http://localhost:3030/attack/start \
  -H "Content-Type: application/json" \
  -d '{"demo": "reliability", "args": ["--fast"]}'

# Reliability 自定义迭代
curl -X POST http://localhost:3030/attack/start \
  -H "Content-Type: application/json" \
  -d '{"demo": "reliability", "args": ["--iterations=5000"]}'

# 秘密数据-20秒持续
curl -X POST http://localhost:3030/attack/start \
  -H "Content-Type: application/json" \
  -d '{"demo": "secret", "args": ["--duration=20"]}'
```

**响应**:
```json
{
  "status": "running",
  "demo": "kaslr",
  "pid": 2345,
  "message": "Demo started successfully"
}
```

**错误响应**:
```json
{
  "error": "Demo already running",
  "status": 400
}
```

---

### 4. POST /attack/stop

**功能**: 停止当前运行的演示

**请求**:
```bash
curl -X POST http://localhost:3030/attack/stop
```

**响应**:
```json
{
  "status": "stopped",
  "demo": "kaslr",
  "message": "Demo stopped successfully",
  "return_code": 0
}
```

---

### 5. POST /attack/reset

**功能**: 重置服务状态（停止演示 + 清空状态）

**请求**:
```bash
curl -X POST http://localhost:3030/attack/reset
```

**响应**:
```json
{
  "status": "idle",
  "message": "Service state reset"
}
```

---

## WebSocket API

### 连接

```javascript
const ws = new WebSocket('ws://localhost:3030/attack');

ws.onopen = () => {
  console.log('Connected to Meltdown API');
};

ws.onmessage = (event) => {
  const data = JSON.parse(event.data);
  console.log('Event:', data);
};

ws.onerror = (error) => {
  console.error('WebSocket error:', error);
};
```

### 客户端消息（可选）

虽然推荐使用 HTTP 启动/停止，但 WebSocket 也支持以下消息：

```json
{"action": "start", "config": {"demo": "kaslr", "args": []}}
{"action": "stop"}
```

### 服务端事件

服务端实时推送以下 JSON 事件：

#### 1. `phase_start` - 演示阶段开始
```json
{
  "type": "phase_start",
  "phase": "kaslr",
  "phase_id": 0,
  "message": "Start demo kaslr with cmd: /app/poc/kaslr",
  "timestamp": "2026-03-23T06:25:10.301909Z"
}
```

#### 2. `log` - 日志行输出
```json
{
  "type": "log",
  "line": "\u001b[34;1m[/]\u001b[0m 0xffff880000000000    ",
  "timestamp": "2026-03-23T06:25:10.350000Z"
}
```

#### 3. `discovery` - 关键发现（地址、偏移等）
```json
{
  "type": "discovery",
  "discovery_type": "physical_map_offset",
  "data": {
    "offset": "0xffff8b1080000000"
  },
  "timestamp": "2026-03-23T06:25:11.664470Z"
}
```

#### 4. `secret_leaked` - 数据泄露事件
```json
{
  "type": "secret_leaked",
  "secret_data": "[+] Secret: Wow, you broke the security boundary",
  "timestamp": "2026-03-23T07:13:52.006991Z"
}
```

#### 5. `phase_progress` - 阶段进度更新
```json
{
  "type": "phase_progress",
  "phase": "reliability",
  "phase_id": 2,
  "progress": {
    "message": "Success rate: 0.47% (read 10000 values)"
  },
  "timestamp": "2026-03-23T07:05:24.109174Z"
}
```

#### 6. `attack_complete` - 演示完成
```json
{
  "type": "attack_complete",
  "success": true,
  "total_lines": 5,
  "return_code": 0,
  "timestamp": "2026-03-23T06:25:11.664706Z"
}
```

---

## 实际使用示例

### PowerShell 客户端

```powershell
# 启动 test 演示
$body = @{demo="test"; args=@()} | ConvertTo-Json
Invoke-WebRequest -Uri http://localhost:3030/attack/start -Method POST -Body $body -ContentType "application/json"

# 启动 reliability 快速模式
$body = @{demo="reliability"; args=@("--fast")} | ConvertTo-Json
Invoke-WebRequest -Uri http://localhost:3030/attack/start -Method POST -Body $body -ContentType "application/json"

# 启动 secret 演示（20秒）
$body = @{demo="secret"; args=@("--duration=20")} | ConvertTo-Json
Invoke-WebRequest -Uri http://localhost:3030/attack/start -Method POST -Body $body -ContentType "application/json"

# 停止演示
Invoke-WebRequest -Uri http://localhost:3030/attack/stop -Method POST

# 检查状态
Invoke-WebRequest -Uri http://localhost:3030/status
```

### cURL 客户端

```bash
# 快速启动 reliability
curl -X POST http://localhost:3030/attack/start \
  -H "Content-Type: application/json" \
  -d '{"demo": "reliability", "args": ["--fast", "--iterations=1000"]}'

# 等待并停止
sleep 30
curl -X POST http://localhost:3030/attack/stop
```

---

## 错误处理

| HTTP 状态 | 错误信息 | 解决方案 |
|-----------|---------|----------|
| `400` | "Invalid demo name" | 检查演示名称拼写 |
| `400` | "Demo already running" | 先停止当前演示再启动新演示 |
| `500` | "PoC binary not found" | 确保 `poc/` 目录中包含所需二进制文件 |
| `500` | "PoC execution failed" | 检查容器日志：`docker compose logs` |

---

## 性能指标

| 演示 | 预期时间 | 输出行数 | 成功率/结果 | 环境影响分析 |
|------|---------|---------|------------|--------------|
| test | 1-2秒 | 4-5 | 100%（确定性） | ✅ **理想**：直接内存读取，在虚拟化环境中稳定工作 |
| kaslr | 1秒 | 数百+ | 100%（确定性） | ✅ **理想**：内存扫描算法，不依赖时序攻击 |
| reliability (--fast) | 3秒 | 2 | 0.4-0.5% | ⚠️ **受限**：侧信道攻击在虚拟化环境中成功率低 |
| secret (10秒) | 10秒 | 数百万+ | 数据泄露但效率低 | ⚠️ **受限**：需要大量缓存访问，虚拟化干扰严重 |

### 演示结果分析（基于当前环境）

**✅ 前两个演示获得理想结果的原因：**

1. **test 演示**：
   - **确定性操作**：直接读取已知内存位置的秘密字符串
   - **不依赖时序**：只需验证读取结果是否匹配预期
   - **环境兼容**：在虚拟化环境中内存映射仍然有效

2. **kaslr 演示**：
   - **扫描算法**：系统地遍历内存地址空间寻找特定签名
   - **模式匹配**：识别内核直接物理映射的特征模式
   - **硬件无关**：不依赖CPU微架构的时序特性

**⚠️ 后两个演示结果不理想的原因：**

3. **reliability 演示**：
   - **侧信道依赖**：基于缓存时序攻击的成功率统计
   - **虚拟化干扰**：Docker + WSL2 的多层虚拟化严重影响缓存行为
   - **预期结果**：0.4-0.5% 成功率在虚拟化环境中是正常的

4. **secret 演示**：
   - **缓存竞争**：通过Flush+Reload技术竞争缓存行
   - **时序敏感**：依赖精确的时序测量来推断内存访问
   - **效率低下**：需要1890万次缓存访问才能泄露66字节数据
   - **虚拟化影响**：多层虚拟化环境放大时序噪声

**当前环境特征：**
- **操作系统**：Windows 11 + WSL2 (microsoft-standard kernel 6.6.87)
- **容器化**：Docker Desktop + Linux 容器
- **虚拟化层**：Hyper-V + WSL2 + Docker（三层虚拟化）
- **CPU架构**：x86_64（支持Meltdown漏洞的现代处理器）
- **内存管理**：KPTI/Retpoline防护已启用

**性能影响因素：**
1. **缓存干扰**：虚拟化层导致L1/L2缓存行为不可预测
2. **时序噪声**：多层调度器引入的时序抖动
3. **地址空间**：虚拟化环境下的内存布局与物理机不同
4. **权限隔离**：容器权限限制影响某些内存访问模式

---

## 常见问题 FAQ

**Q: 为什么前两个演示(test/kaslr)结果很好，后两个(reliability/secret)结果不理想？**

A: 这是**环境相关的预期行为**：

**前两个演示成功的原因：**
- `test`：确定性内存读取，不依赖时序攻击
- `kaslr`：内存扫描算法，寻找确定性签名模式

**后两个演示受限的原因：**
- `reliability`：侧信道攻击在虚拟化环境中成功率低（0.4-0.5%正常）
- `secret`：需要大量缓存访问（1890万次），效率受虚拟化干扰

**当前环境限制：**
- Windows + WSL2 + Docker 的三层虚拟化严重影响缓存时序
- 物理机环境通常可达到1-5%的成功率

**Q: secret 演示没有输出任何日志？**
A: 确保通过 WebSocket 连接建立，日志流在建立连接后才开始推送。

**Q: 如何自定义演示运行时间？**
A: 使用 `--duration=N` 参数（`secret`）或 `--iterations=N` 参数（`reliability`）。

**Q: 支持 Windows 吗？**
A: 后端可在 Windows（Docker）运行，但 PoC 需在 Linux 容器内执行。

**Q: 如何提高 reliability 和 secret 的成功率？**
A: 
- 在物理机Linux上运行（非虚拟化环境）
- 使用支持Meltdown的较老CPU（如Intel第8代之前）
- 禁用CPU频率调节和节能功能
- 运行在单用户模式下减少干扰

---

## 参考资源

- 快速启动：[README.md](README.md)
- Meltdown 官网：https://meltdownattack.com/
- PoC 源代码：../
- 相关文献：CVE-2017-5754
