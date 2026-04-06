# ZombieLoad PoC 后端服务部署指南

这是一个完整的后端框架，用于通过HTTP和WebSocket接口远程执行ZombieLoad漏洞演示。前端可以根据API文档访问本服务。

## 快速开始

### 前置要求

- **Windows Variant3**: Windows 10/11，管理员权限，禁用内核隔离 (关闭内存完整性)
- **Linux Variant**: Linux系统，支持Intel TSX（Variant2）或特权（Variant1/4）
- **Python 3.8+** （本地运行时）
- **Docker + docker-compose** （容器化部署）

### 方案一：本地运行（开发模式）

#### 1. 编译POC二进制文件

对于**Windows Variant3**：
```bash
cd attacker/variant3_windows
make.bat  # Windows命令行
# 或者在PowerShell中
.make.bat
```

对于**Linux变体**：
```bash
# Variant1 (需要root)
cd attacker/variant1_linux
make

# Variant2 (无特权)
cd attacker/variant2_linux
make

# Variant4 (modular)
cd attacker/variant4_linux
make
```

#### 2. 启动API服务

```bash
cd api_server
pip install -r requirements.txt
python main.py
```

服务将在 `http://localhost:3030` 启动。

### 方案二：Docker容器部署（推荐）

#### 1. 将POC二进制复制到容器镜像中

首先确保POC已在本地编译完成。然后在项目根目录执行：

```bash
# 构建镜像（会自动打包已编译的二进制）
docker-compose build

# 启动服务
docker-compose up -d

# 查看日志
docker-compose logs -f api_server

# 停止服务
docker-compose down
```

#### 2. 验证服务运行

```bash
# 检查容器状态
docker-compose ps

# 调用API确认服务正常
curl http://localhost:3030/status
```

## API使用示例

### HTTP请求示例

#### 启动攻击
```bash
curl -X POST http://localhost:3030/attack/start \
  -H "Content-Type: application/json" \
  -d '{
    "variant": "variant3_windows",
    "cpu_affinity": 0
  }'
```

#### 停止攻击
```bash
curl -X POST http://localhost:3030/attack/stop
```

#### 获取服务状态
```bash
curl http://localhost:3030/status
```

### WebSocket连接示例

#### HTML客户端
```html
<!DOCTYPE html>
<html>
<head>
    <title>ZombieLoad PoC</title>
    <style>
        body { font-family: monospace; padding: 20px; }
        .histogram { background: #f0f0f0; padding: 10px; margin: 10px 0; white-space: pre; }
        .controls { margin: 10px 0; }
        button { padding: 10px; cursor: pointer; }
    </style>
</head>
<body>
    <h1>ZombieLoad PoC Web Interface</h1>
    <div class="controls">
        <button onclick="startAttack()">Start Attack</button>
        <button onclick="stopAttack()">Stop Attack</button>
    </div>
    <div id="histogram" class="histogram">Waiting for data...</div>
    <div id="logs" style="height: 300px; overflow-y: auto; border: 1px solid #ccc; padding: 10px;"></div>

    <script>
        const ws = new WebSocket('ws://localhost:3030/attack');

        ws.onopen = () => {
            console.log('WebSocket connected');
        };

        ws.onmessage = (event) => {
            const msg = JSON.parse(event.data);
            
            if (msg.type === 'histogram_update' && msg.histogram) {
                let histDisplay = '';
                for (const [char, count] of Object.entries(msg.histogram)) {
                    const bars = '#'.repeat(Math.min(count / 10, 60));
                    histDisplay += `${char}: (${String(count).padStart(4)}) ${bars}\n`;
                }
                document.getElementById('histogram').textContent = histDisplay;
            }
            
            // 添加日志
            const logsDiv = document.getElementById('logs');
            const line = document.createElement('div');
            if (msg.type === 'error') {
                line.style.color = 'red';
            }
            line.textContent = `[${msg.type}] ${msg.message || msg.char || JSON.stringify(msg)}`;
            logsDiv.appendChild(line);
            logsDiv.scrollTop = logsDiv.scrollHeight;
        };

        ws.onerror = (error) => {
            console.error('WebSocket error:', error);
        };

        function startAttack() {
            ws.send(JSON.stringify({
                action: 'start',
                config: {
                    variant: 'variant3_windows',
                    cpu_affinity: 0
                }
            }));
        }

        function stopAttack() {
            ws.send(JSON.stringify({
                action: 'stop'
            }));
        }
    </script>
</body>
</html>
```

## 系统文件结构

```
ZombieLoad-master/
├── api_server/                    # 后端API服务
│   ├── main.py                    # FastAPI应用主程序
│   ├── Dockerfile                 # Docker容器定义
│   ├── requirements.txt            # Python依赖
│   └── README.md                  # API服务详细文档
├── docker-compose.yml              # 容器编排配置
├── attacker/
│   ├── variant1_linux/
│   │   ├── main.c
│   │   ├── Makefile
│   │   ├── cacheutils.h
│   │   └── leak                   # 编译后的二进制（需要编译）
│   ├── variant2_linux/
│   │   └── ...
│   ├── variant3_windows/          # 推荐用于Windows
│   │   ├── main.c
│   │   ├── make.bat
│   │   ├── cacheutils_win.h
│   │   └── leak.exe               # 编译后的二进制（需要编译）
│   └── variant4_linux/
│       └── ...
├── victim/
│   ├── userspace_linux_windows/
│   │   ├── secret.c
│   │   ├── Makefile
│   │   └── secret.exe / secret    # 受害者程序（可选）
│   └── ...
└── README.md                        # 本文档
```

## 环境配置

### Windows Variant3 环境准备

1. **禁用内核隔离**
   - 打开"Windows安全中心" → "设备安全性" → "内核隔离"
   - 关闭"内存完整性"
   - **重启系统**

2. **确认超线程**
   ```powershell
   # 在PowerShell中运行
   .\coreinfo64.exe -ht
   ```
   查看物理核与逻辑核的映射（如物理核0 = CPU0+CPU1）

3. **以管理员身份运行**
   - 启动CMD或PowerShell时必须使用"以管理员身份运行"
   - 运行Python服务也需要管理员权限

### Linux Variant1 环境准备

关闭ASLR与KPTI（需要root）：
```bash
# 方法1：通过内核启动参数（需要修改grub）
sudo vim /etc/default/grub
# 在GRUB_CMDLINE_LINUX中添加：nopti nokaslr
sudo update-grub
sudo reboot

# 方法2：运行时禁用ASLR
sudo sh -c 'echo 0 > /proc/sys/kernel/randomize_va_space'

# 运行攻击（以root身份）
sudo taskset -c 1 ./leak
```

### Linux Variant2 环境准备

```bash
# 检查CPU是否支持TSX
grep -o 'rtm' /proc/cpuinfo | head -1

# 运行攻击（无需特权）
taskset -c 1 ./leak
```

## 故障排除

### 问题1：连接refused / 服务启动失败

**原因**：Python依赖未安装或路径错误

**解决**：
```bash
cd api_server
pip install --upgrade pip
pip install -r requirements.txt
python main.py
```

### 问题2：找不到POC二进制文件

**原因**：二进制文件未编译或路径不对

**解决**：
```bash
# 检查二进制是否存在
ls attacker/variant3_windows/leak.exe  # Windows
ls attacker/variant2_linux/leak        # Linux

# 如未存在，重新编译
cd attacker/variant3_windows && make.bat  # Windows
cd attacker/variant2_linux && make         # Linux
```

### 问题3：Windows Permission Denied / 创建共享内存失败

**原因**：未以管理员身份运行

**解决**：
```powershell
# 右键"以管理员身份运行" CMD/PowerShell
# 然后执行
cd C:\path\to\api_server
python main.py
```

### 问题4：Linux权限问题 (Variant1)

**原因**：未以root身份运行

**解决**：
```bash
sudo python main.py
```

### 问题5：没有看到数据泄露 / Histogram全是噪声

**原因**：
- CPU不易感（如新代CPU已有MDS防护）
- 超线程配置不对
- 受害者进程未在同一物理核运行

**检查**：
```powershell
# Windows检查
Get-SpeculationControlSettings  # 查看MDSHardwareVulnerable状态
# 如果为False，说明CPU已免疫

# Linux检查
grep -i mds /proc/cpuinfo
```

## 前端集成

详见 [api_server/README.md](api_server/README.md) 中的"前端集成示例"部分。

支持的客户端类型：
- **JavaScript/HTML** - 浏览器Web界面
- **Python** - 使用websockets库
- **任何语言** - 支持标准HTTP和WebSocket协议

## 扩展开发

### 添加新变体

在 `api_server/main.py` 的 `run_poc_demo()` 函数中：

```python
elif variant == "my_variant":
    bin_name = "my_attack_binary"
    # 添加变体特定的逻辑
```

### 自定义输出解析

修改 `parse_zombieload_output()` 函数以处理新的输出格式。

## 性能优化

- **CPU亲和性**：用 `cpu_affinity` 参数指定核心（尤其重要）
- **内存**：确保足够RAM用于缓存操作
- **网络**：WebSocket本身开销小，但大图表更新可能有延迟

## 生产部署建议

1. **使用反向代理**（如Nginx/Apache）
2. **启用HTTPS/WSS**安全连接
3. **添加身份验证和授权**
4. **设置请求限流**（如防止并发攻击）
5. **监控服务运行状态**
6. **定期更新依赖**以修复安全漏洞

## 参考资源

- [ZombieLoad完整论文](https://zombieload.com/zombieload.pdf)
- [官方GitHub仓库](https://github.com/mm0/ZombieLoad)
- [FastAPI文档](https://fastapi.tiangolo.com/)
- [WebSocket简介](https://en.wikipedia.org/wiki/WebSocket)

## 许可证

遵循ZombieLoad原始项目的许可证。
