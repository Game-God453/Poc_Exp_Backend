# ZombieLoad PoC 后端服务

一个**完整的HTTP/WebSocket后端框架**，用于远程执行ZombieLoad漏洞演示，前端可根据API文档直接调用。

> 💡 **快速开始？** 仅需3行命令启动服务！查看 [快速开始指南](./QUICKSTART.md)

---

## 📌 核心特性

✅ **完整的后端框架**
- FastAPI + WebSocket 实时推送
- HTTP RESTful接口
- 自动输出解析和格式化

✅ **即开即用**
- 🎨 专业Web UI（响应式设计）
- 🖥️ Python命令行客户端
- 📚 完整文档体系

✅ **灵活部署**
- 本地Python直接运行
- Docker一键容器化
- 支持Windows和Linux

✅ **多变体支持**
- Variant1/2/4 Linux版本
- Variant3 Windows版本（推荐）
- 灵活的扩展机制

---

## 🚀 3分钟快速开始

### Windows

```cmd
.\start.bat
```

### Linux

```bash
bash start.sh
```

### Docker

```bash
docker-compose up --build -d
```

然后打开浏览器访问：**http://localhost:3030**

---

## 📖 文档导航

| 文档 | 用途 |
|------|------|
| **[QUICKSTART.md](./QUICKSTART.md)** | ⚡ 3分钟快速上手（**从这里开始**） |
| **[DEPLOYING.md](./DEPLOYING.md)** | 📚 完整部署和配置指南 |
| **[BACKEND_SUMMARY.md](./BACKEND_SUMMARY.md)** | 📋 后端实现总结 |
| **[api_server/README.md](./api_server/README.md)** | 🔗 API接口完整文档 |

---

## 🎯 适用场景

- **学术研究** - 理解CPU微架构漏洞
- **安全培训** - 演示侧信道分析技术
- **POC展示** - 演示ZombieLoad攻击效果
- **对比测试** - 在不同CPU和OS上测试

---

## 📦 项目结构

```
ZombieLoad-master/
├── api_server/                    # ⭐ 后端服务系统
│   ├── main.py                    # FastAPI应用（核心）
│   ├── index.html                 # 🌐 Web前端界面
│   ├── client.py                  # 🖥️ CLI客户端
│   ├── Dockerfile                 # Docker定义
│   └── README.md                  # API文档
│
├── attacker/                      # 攻击者POC代码
│   ├── variant1_linux/
│   ├── variant2_linux/
│   ├── variant3_windows/          # 📌 Windows推荐版本
│   └── variant4_linux/
│
├── victim/                        # 受害者程序
│
├── start.bat                      # Windows快速启动
├── start.sh                       # Linux快速启动
├── docker-compose.yml              # Docker编排
├── QUICKSTART.md                  # 快速开始指南
├── DEPLOYING.md                   # 部署详细文档
├── BACKEND_SUMMARY.md             # 后端总结
└── README.md                      # 本文件
```

---

## 🔌 API 快速参考

### HTTP接口
```bash
# 检查服务状态
curl http://localhost:3030/status

# 启动攻击
curl -X POST http://localhost:3030/attack/start \
  -H "Content-Type: application/json" \
  -d '{"variant":"variant3_windows"}'

# 停止攻击
curl -X POST http://localhost:3030/attack/stop
```

### WebSocket接口
```javascript
const ws = new WebSocket('ws://localhost:3030/attack');
ws.send(JSON.stringify({
  action: 'start',
  config: { variant: 'variant3_windows' }
}));
ws.onmessage = (e) => console.log(JSON.parse(e.data));
```

完整API文档查看：[api_server/README.md](./api_server/README.md)

---

## 💻 系统要求

### Windows Variant3
- Windows 10/11
- Python 3.8+
- 管理员权限
- 禁用内核隔离（关闭内存完整性）

### Linux Variant2/4
- Linux系统
- Python 3.8+
- GCC编译工具
- CPU支持TSX/Hyper-Threading

### Docker
- Docker 20.10+
- docker-compose 1.29+

---

## 🎓 工作原理

```
前端(浏览器)
    ↓↑ HTTP / WebSocket
FastAPI后端
    ↓↑ 异步子进程
POC二进制 → 输出直方图
    ↓
后端解析 → WebSocket推送
    ↓
前端实时显示
```

---

## 🔍 从这里开始

### 第一次使用？
1. 阅读 [QUICKSTART.md](./QUICKSTART.md)（5分钟）
2. 按照指南启动服务
3. 在浏览器访问 http://localhost:3030

### 深入了解？
1. 查看 [DEPLOYING.md](./DEPLOYING.md)（完整指南）
2. 阅读 [api_server/README.md](./api_server/README.md)（API规范）
3. 查看 [BACKEND_SUMMARY.md](./BACKEND_SUMMARY.md)（架构设计）

### 遇到问题？
1. 查看 [DEPLOYING.md#故障排除](./DEPLOYING.md#故障排除)
2. 检查服务日志：`docker-compose logs -f`
3. 验证端口：`curl http://localhost:3030/status`

---

## 📊 实时演示

Web UI自动展示：
- 📈 实时直方图（字符泄露统计）
- 📝 实时日志流
- 🎛️ 攻击参数控制
- 💻 系统元数据

---

## 🛠️ 技术栈

- **后端框架**: FastAPI (Python)
- **实时通信**: WebSocket
- **容器化**: Docker + docker-compose
- **前端**: HTML5 + CSS3 + JavaScript
- **异步处理**: asyncio

---

## 📄 文件说明

### 核心文件
| 文件 | 大小 | 说明 |
|------|------|------|
| `api_server/main.py` | ~500行 | FastAPI应用 |
| `api_server/index.html` | ~800行 | Web前端 |
| `api_server/client.py` | ~300行 | CLI客户端 |

### 配置文件
| 文件 | 说明 |
|------|------|
| `docker-compose.yml` | Docker容器编排 |
| `api_server/Dockerfile` | Docker镜像构建 |
| `api_server/requirements.txt` | Python依赖 |
| `start.bat` / `start.sh` | 一键启动脚本 |

### 文档
所有文档都在Markdown格式，可直接在VS Code或GitHub查看。

---

## 🤝 扩展开发

### 添加新消息类型
编辑 `api_server/main.py` 的 `parse_zombieload_output` 函数

### 自定义前端
修改 `api_server/index.html` 的样式和布局

### 支持新变体
在 `main.py` 中添加新的变体判断逻辑

详见：[DEPLOYING.md#扩展开发](./DEPLOYING.md#扩展开发)

---

## ⚠️ 重要提示

- **Variant3需要管理员权限** - 涉及内核级共享内存操作
- **需要禁用内核隔离** - Windows Variant3需要关闭内存完整性
- **不建议在生产系统运行** - 该漏洞可能影响系统稳定性
- **CPU支持有限** - 某些新代Intel CPU已防护，泄露可能较少

---

## 📚 参考资源

| 资源 | 链接 |
|------|------|
| ZombieLoad论文 | https://zombieload.com/zombieload.pdf |
| CVE-2018-12130 | https://cve.mitre.org/cgi-bin/cvename.cgi?name=CVE-2018-12130 |
| Intel PSIRT | https://www.intel.com/security |

---

## 📞 常见问题

**Q: 怎样最快启动？**
A: 只需3行命令，查看 [QUICKSTART.md](./QUICKSTART.md)

**Q: 如何使用Web UI？**
A: 启动后在浏览器打开 http://localhost:3030

**Q: 支持远程访问吗？**
A: 支持！后端可部署在任何服务器，远程访问或部署到云端

**Q: 遇到问题如何解决？**
A: 查看 [DEPLOYING.md#故障排除](./DEPLOYING.md#故障排除)

---

## 📄 许可证

遵循ZombieLoad原始项目许可证。

---

**版本**: 1.0.0  
**最后更新**: 2024年3月  
**维护者**: GitHub Copilot

**立即开始** → [QUICKSTART.md](./QUICKSTART.md) ⚡
