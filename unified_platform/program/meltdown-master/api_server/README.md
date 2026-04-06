# Meltdown PoC 后端服务

基于 **FastAPI + Docker + WebSocket** 的 Meltdown 漏洞 PoC 演示平台。支持多个演示场景，通过 HTTP REST API 和 WebSocket 实时流提供完整的漏洞验证和教学功能。

注意：接入 `Poc_Exp_Backend-main` 时，统一使用根目录的 `API.md` 和 `module_spec.json`，控制接口以 `/attack/status`、`/attack/start`、`/attack/stop`、`/attack/reset` 和 `WS /attack` 为准。

## 📁 目录结构

```
api_server/
├── main.py                 # FastAPI 服务核心代码
├── requirements.txt         # Python 依赖列表
├── Dockerfile              # 容器镜像定义
├── docker-compose.yml      # Docker 编排配置
├── README.md               # 本文件
├── API.md                  # 详细接口文档
└── poc/                    # PoC 可执行文件目录
    ├── test                # 基础测试演示
    ├── kaslr               # ASLR 绕过演示
    ├── reliability         # 可靠性测试
    ├── secret              # 秘密数据泄露
    ├── physical_reader     # 物理内存读取
    ├── memory_filler       # 内存填充工具
    └── memdump             # 内存转储工具
```

## 🚀 快速开始

### 前提条件
- Docker & Docker Compose
- Linux 内核（支持 Meltdown 漏洞，需 KPTI/Retpoline 防护）
- PoC 二进制文件已编译

### 一键启动

```bash
cd api_server

# 构建镜像
docker compose build

# 启动服务（后台运行）
docker compose up -d

# 查看日志
docker compose logs -f

# 停止服务
docker compose down
```

### 验证服务

```bash
# 检查服务状态
curl http://localhost:3030/status

# 获取系统信息
curl http://localhost:3030/metadata
```

## 📋 支持的演示

| 演示 | 命令 | 描述 | 时间 | 结果评估 |
|------|------|------|------|----------|
| **test** | `test` | 基础功能测试，验证 Meltdown 可读取内存 | ~1-2秒 | ✅ **理想**：确定性验证 |
| **kaslr** | `kaslr` | 扫描内核地址空间，绕过 ASLR | ~1秒 | ✅ **理想**：成功扫描偏移 |
| **reliability** | `reliability --fast` | 评估漏洞成功率（快速模式） | ~3秒 | ⚠️ **受限**：虚拟化环境0.4-0.5% |
| **secret** | `secret --duration=10` | 泄露受保护的秘密数据（10秒） | 可配置 | ⚠️ **受限**：效率低（1890万次访问） |
| **physical_reader** | `physical_reader` | 读取物理内存 | 可配置 | - |
| **memory_filler** | `memory_filler` | 填充内存以增加攻击概率 | 可配置 | - |
| **memdump** | `memdump` | 转储内存内容 | 可配置 | - |

## 💻 API 快速参考

### HTTP REST 端点

```bash
# 启动演示
curl -X POST http://localhost:3030/attack/start \
  -H "Content-Type: application/json" \
  -d '{"demo": "kaslr", "args": []}'

# 停止演示
curl -X POST http://localhost:3030/attack/stop

# 查看状态
curl http://localhost:3030/status

# 获取元数据
curl http://localhost:3030/metadata

# 重置状态
curl -X POST http://localhost:3030/attack/reset
```

### WebSocket 连接

```bash
# 使用 websocat 或其他 WebSocket 客户端
websocat ws://localhost:3030/attack
```

## 🔧 配置选项

### reliability 参数
```bash
# 快速模式（减少重试次数）
{"demo": "reliability", "args": ["--fast"]}

# 自定义迭代次数
{"demo": "reliability", "args": ["--iterations=5000"]}

# 组合使用
{"demo": "reliability", "args": ["--fast", "--iterations=1000"]}
```

### secret 参数
```bash
# 自定义运行时间（秒）
{"demo": "secret", "args": ["--duration=20"]}

# 快速演示（5秒）
{"demo": "secret", "args": ["--duration=5"]}
```

## 📊 事件流（WebSocket）

服务端实时推送以下事件类型：

```json
{"type": "phase_start", "phase": "kaslr", ...}           // 演示开始
{"type": "log", "line": "[+] Physical address: 0x..."}  // 日志行
{"type": "discovery", "discovery_type": "...", ...}     // 关键发现
{"type": "secret_leaked", "secret_data": "..."}         // 数据泄露
{"type": "phase_progress", "progress": {...}}           // 进度更新
{"type": "attack_complete", "success": true, ...}       // 演示结束
```

详见 [API.md](API.md) 获得完整接口规范。

## 🐛 故障排除

| 问题 | 解决方案 |
|------|----------|
| 容器无法启动 | 检查 `docker compose logs` 输出，确保 Python 依赖已安装 |
| 连接超时 | 确认容器正在运行：`docker compose ps` |
| PoC 失败（权限错误） | 确保 `docker-compose.yml` 中启用了 `privileged: true` |
| 低成功率（<1%） | 这在虚拟化环境中正常；物理机通常达到 1-5% |
| test/kaslr 结果不理想 | 检查容器日志，可能存在权限或环境问题 |
| reliability/secret 效率低下 | **环境限制**：当前 Windows+WSL2+Docker 三层虚拟化严重影响侧信道攻击 |

### 环境分析与结果解释

**当前运行环境：**
- **操作系统**：Windows 11 + WSL2 (microsoft-standard kernel 6.6.87)
- **容器化**：Docker Desktop + Linux 容器
- **虚拟化层**：Hyper-V → WSL2 → Docker（三层虚拟化）

**演示结果分析：**

**✅ 表现良好的演示：**
- `test`、`kaslr`：确定性操作，不依赖CPU时序特性

**⚠️ 受环境限制的演示：**
- `reliability`、`secret`：依赖侧信道攻击，虚拟化环境干扰严重
- **reliability**：0.4-0.5% 成功率是虚拟化环境的正常表现
- **secret**：需要大量缓存访问（1890万次）才能泄露数据

**改进建议：**
- 在物理Linux机器上运行可获得更好的结果
- 禁用CPU频率调节和节能功能
- 使用支持Meltdown的较老CPU架构

## 📚 更多信息

- 详细接口文档：[API.md](API.md)
- PoC 源代码：[../](../)
- Meltdown 论文：https://meltdownattack.com/