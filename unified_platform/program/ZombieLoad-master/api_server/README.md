# ZombieLoad PoC Attack API Server

FastAPI服务器，用于通过HTTP和WebSocket接口远程执行ZombieLoad攻击演示。

## 本地快速启动（开发环境）

### 前置要求

- Python 3.8+
- ZombieLoad POC二进制文件编译完成

### 安装依赖

```bash
cd api_server
pip install -r requirements.txt
```

### 运行服务器

```bash
python main.py
```

或者使用uvicorn直接运行：

```bash
uvicorn main:app --host 0.0.0.0 --port 3030
```

服务器将在 `http://localhost:3030` 启动。

## Docker部署（推荐）

### 一键部署

如果已安装Docker和docker-compose，可以在项目根目录执行：

```bash
# 构建镜像并启动容器
docker-compose up --build

# 后台运行
docker-compose up -d --build

# 查看日志
docker-compose logs -f api_server

# 停止服务
docker-compose down
```

### 手动Docker构建

```bash
# 构建镜像
docker build -t zombieload-api:latest -f api_server/Dockerfile .

# 运行容器（选项1：Windows Variant3）
docker run -it --rm \
  -p 3030:3030 \
  -e ZOMBIELOAD_POC_ROOT=/app/poc \
  -e PORT=3030 \
  zombieload-api:latest

# 运行容器（选项2：Linux Variant1/2/4）
docker run -it --rm \
  -p 3030:3030 \
  --privileged \
  -e ZOMBIELOAD_POC_ROOT=/app/poc \
  -e PORT=3030 \
  zombieload-api:latest
```

## API文档

### HTTP接口

#### 1. 检查服务状态
```bash
curl http://localhost:3030/status
```

**响应：**
```json
{
  "status": "idle",
  "timestamp": "2024-03-21T10:00:00.000Z",
  "message": "ZombieLoad PoC service ready",
  "version": "1.0.0"
}
```

#### 2. 启动攻击
```bash
curl -X POST http://localhost:3030/attack/start \
  -H "Content-Type: application/json" \
  -d '{
    "variant": "variant3_windows",
    "cpu_affinity": 0,
    "args": []
  }'
```

**请求参数：**
- `variant` (string): 攻击变体，可选值：
  - `variant1_linux` - Linux特权攻击（速度最快，需要root）
  - `variant2_linux` - Linux非特权+TSX（无特权需求，需TSX支持）
  - `variant3_windows` - Windows非特权（推荐用于Windows）
  - `variant4_linux` - Linux模块化变体
- `cpu_affinity` (int, 可选): CPU亲和性，指定运行的CPU核心
- `args` (array, 可选): 额外的命令行参数

**响应：**
```json
{
  "status": "running",
  "message": "Attack started with variant variant3_windows",
  "pid": 12345,
  "timestamp": "2024-03-21T10:00:00.000Z"
}
```

#### 3. 停止攻击
```bash
curl -X POST http://localhost:3030/attack/stop
```

**响应：**
```json
{
  "status": "stopped",
  "message": "Attack stopped successfully",
  "timestamp": "2024-03-21T10:00:00.000Z"
}
```

#### 4. 重置状态
```bash
curl -X POST http://localhost:3030/attack/reset
```

**响应：**
```json
{
  "status": "reset",
  "message": "Attack state reset successfully",
  "timestamp": "2024-03-21T10:00:00.000Z"
}
```

#### 5. 获取系统元数据
```bash
curl http://localhost:3030/metadata
```

**响应：**
```json
{
  "os": "Windows 10",
  "kernel": "10.0.19045",
  "arch": "AMD64",
  "cpu": "Intel(R) Core(TM) i5-1235U CPU @ 1.30GHz",
  "hostname": "DESKTOP-ABC123",
  "timestamp": "2024-03-21T10:00:00.000Z"
}
```

### WebSocket接口

#### 连接地址
```
ws://localhost:3030/attack
```

#### 客户端发送消息

**1. 启动攻击**
```json
{
  "action": "start",
  "config": {
    "variant": "variant3_windows",
    "cpu_affinity": 0,
    "args": []
  }
}
```

**2. 停止攻击**
```json
{
  "action": "stop"
}
```

#### 服务器推送消息

**1. 阶段开始**
```json
{
  "type": "phase_start",
  "phase": "initialize",
  "phase_id": 0,
  "message": "ZombieLoad attack started",
  "data": {
    "threshold": 150
  },
  "timestamp": "2024-03-21T10:00:00.000Z"
}
```

**2. 直方图更新**
```json
{
  "type": "histogram_update",
  "char": "K",
  "count": 1303,
  "histogram": {
    "A": 0,
    "B": 0,
    ...
    "K": 1303,
    ...
    "Z": 1
  },
  "timestamp": "2024-03-21T10:00:01.000Z"
}
```

**3. 日志消息**
```json
{
  "type": "log",
  "message": "[+] Flush+Reload Threshold: 150",
  "timestamp": "2024-03-21T10:00:00.000Z"
}
```

**4. 错误消息**
```json
{
  "type": "error",
  "message": "Create mapping failed",
  "timestamp": "2024-03-21T10:00:00.000Z"
}
```

**5. 攻击完成**
```json
{
  "type": "attack_complete",
  "success": true,
  "return_code": 0,
  "final_histogram": {
    "A": 0,
    "B": 1,
    ...
    "K": 1303,
    ...
    "Z": 1
  },
  "timestamp": "2024-03-21T10:00:10.000Z"
}
```

## 前端集成示例

### JavaScript/TypeScript客户端

```javascript
// 连接WebSocket
const ws = new WebSocket('ws://localhost:3030/attack');

ws.onopen = () => {
  console.log('Connected');
  // 发送启动攻击请求
  ws.send(JSON.stringify({
    action: 'start',
    config: {
      variant: 'variant3_windows',
      cpu_affinity: 0
    }
  }));
};

ws.onmessage = (event) => {
  const message = JSON.parse(event.data);
  
  switch (message.type) {
    case 'phase_start':
      console.log(`Phase started: ${message.phase}`);
      break;
    
    case 'histogram_update':
      console.log(`Got leak: ${message.char} (${message.count} times)`);
      // 更新直方图UI
      updateHistogram(message.histogram);
      break;
    
    case 'attack_complete':
      console.log('Attack finished');
      console.log('Final histogram:', message.final_histogram);
      break;
    
    case 'error':
      console.error('Error:', message.message);
      break;
  }
};

ws.onerror = (error) => {
  console.error('WebSocket error:', error);
};

ws.onclose = () => {
  console.log('Disconnected');
};

// 停止攻击
function stopAttack() {
  ws.send(JSON.stringify({
    action: 'stop'
  }));
}
```

### Python客户端

```python
import asyncio
import json
import websockets

async def main():
    uri = "ws://localhost:3030/attack"
    async with websockets.connect(uri) as websocket:
        # 启动攻击
        await websocket.send(json.dumps({
            "action": "start",
            "config": {
                "variant": "variant3_windows",
                "cpu_affinity": 0
            }
        }))
        
        # 接收消息
        while True:
            try:
                message = json.loads(await websocket.recv())
                
                if message['type'] == 'histogram_update':
                    print(f"Char {message['char']}: {message['count']}")
                
                elif message['type'] == 'attack_complete':
                    print("Attack finished")
                    break
                
                elif message['type'] == 'error':
                    print(f"Error: {message['message']}")
                    break
            except websockets.exceptions.ConnectionClosed:
                break

asyncio.run(main())
```

## 环境变量

| 变量名 | 默认值 | 说明 |
|--------|--------|------|
| `ZOMBIELOAD_POC_ROOT` | `/app/poc` | ZombieLoad POC二进制所在目录 |
| `PORT` | `3030` | 服务监听端口 |

## 故障排除

### 找不到POC二进制文件

确保二进制文件已编译到正确位置：
- Variant3 Windows: `ZombieLoad-master/attacker/variant3_windows/leak.exe`
- Variant1 Linux: `ZombieLoad-master/attacker/variant1_linux/leak`
- Variant2 Linux: `ZombieLoad-master/attacker/variant2_linux/leak`
- Variant4 Linux: `ZombieLoad-master/attacker/variant4_linux/leak`

### Windows权限问题

Variant3 Windows需要**管理员权限**才能创建共享内存映射。请以管理员身份运行服务。

### Linux权限问题

Variant1 Linux需要root权限：
```bash
sudo python main.py
```

其他变体可能需要禁用ASLR：
```bash
echo 0 | sudo tee /proc/sys/kernel/randomize_va_space
```

### 没有泄漏数据

- 确保CPU支持该变体要求的功能（如TSX、超线程等）
- 确保受害者进程在同一物理核的另一个逻辑核上运行
- 某些CPU（如新代Intel）可能已有硬件防护，导致浓度不足

## 扩展开发

### 添加新的变体支持

在`main.py`的`run_poc_demo`函数中添加新的条件分支：

```python
elif variant == "new_variant":
    bin_name = "your_binary_name"
```

### 自定义输出解析

在`parse_zombieload_output`函数中添加新的匹配逻辑来处理POC输出的其他格式。

## 许可证

遵循ZombieLoad原始项目的许可证。
