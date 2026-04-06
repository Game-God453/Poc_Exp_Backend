# ZombieLoad (Variant 3) 实验报告

## 本项目具体说明

ZombieLoad (CVE-2018-12130) 展示了 Intel 处理器在微架构设计上的数据泄露风险。本项目复现了其中的 **Variant 3 (Windows)**，利用微架构数据采样（MDS）技术，证明一个非特权的用户态进程可以推测性地读取同一物理核心上另一个逻辑线程正在处理的数据。该攻击通过诱导处理器在发生异常或微码辅助（Microcode Assist）时，错误地将内部填充缓冲区（Fill Buffer）中的陈旧数据提供给预测执行路径，从而实现跨进程的数据窃取。

## 涉及资源

- **Fill Buffer (填充缓冲区)**
  
  - **位置**: CPU 内部（非架构可见缓冲区）。
  
  - **功能**: 在高速缓存未命中（Cache Miss）时，用于暂存从内存或 L3 缓存取回的数据块。
  
  - **利用**: 当处理器发生特定的架构异常（如访问未映射内存）时，流水线不会立即停止，而是会错误地使用填充缓冲区中的数据继续推测执行。

- **Cache (CPU 缓存 / L1D)**
  
  - **位置**: CPU 一级数据缓存。
  
  - **功能**: 快速数据存储。
  
  - **利用**: 攻击者通过 `Flush+Reload` 技术，利用缓存访问的时间差异作为隐蔽信道（Covert Channel），将填充缓冲区中的数据编码为缓存状态。

- **Intel TSX (Transactional Synchronization Extensions)**
  
  - **注**: 虽 Variant 3 在 Windows 上不强制要求 TSX，但在其他变体中常用于抑制异常导致的崩溃。

- **Hyper-Threading (超线程)**
  
  - **功能**: 允许两个逻辑核心共享同一组物理资源（如填充缓冲区）。
  
  - **利用**: 攻击成功的关键前提。受害者逻辑核将数据加载进物理核共享的缓冲区，攻击者逻辑核从该缓冲区中采样数据。

## 攻击原理

**时间差异产生原理**:

1. **注入与泄露**: 受害者不断加载字符（如 'K'）。由于超线程共享资源，'K' 的数据会经过物理核心的填充缓冲区。

2. **采样**: 攻击者故意触发一个异常访问。在异常处理前，CPU 处于“盲视”状态，会从填充缓冲区抓取最近的一个值（可能是受害者的 'K'）继续执行后续指令。

3. **编码与解码**: 攻击者利用这个抓到的值作为索引访问数组。随后通过测量数组每个位置的访问耗时，耗时最短（Cache Hit）的索引即为泄露的字符。

## 项目核心代码文件

- **`attacker/variant3_windows/main.c`**: 攻击核心程序，负责触发异常访问、执行 `Flush+Reload` 测量以及维护泄露数据的直方图。

- **`attacker/variant3_windows/cacheutils_win.h`**: 提供底层计时（`rdtscp`）和缓存刷新（`clflush`）的 Windows 适配函数。

- **`victim/windows/secret.c`**: 受害者程序，模拟处理机密数据，通过循环不断从内存加载特定字符以填充硬件缓冲区。

- **`attacker/variant3_windows/make.bat`**: Windows 专用编译脚本。

## 运行环境

- **软件环境**:
  
  - **操作系统**: Windows 10/11 (需禁用内核隔离/内存完整性)。
  
  - **工具链**: MinGW-w64 (GCC) 或 Visual Studio (MSVC)。
  
  - **检测工具**: `Coreinfo64.exe` (用于确认超线程拓扑)。

- **硬件环境**:
  
  - **CPU**: Intel 第 6 代至第 9 代 Core 处理器（如 i7-8700）效果最佳。
  
  - **本次实验 CPU**: Intel Core i5-1235U (12th Gen)。
  
  - **注意**: 12 代 CPU 包含 P-core 和 E-core。攻击必须在支持超线程的 **P-core** 上进行。

- **防御状态检查**:
  
  - 通过 `Get-SpeculationControlSettings` 确认 `MDSHardwareVulnerable` 状态。
  
  - 若显示 `False`，代表硬件已免疫，实验结果将呈现高噪声。

## 执行步骤

### 配环境步骤

1. **关闭系统防御**: 进入“Windows 安全中心” -> “设备安全性” -> “内核隔离”，关闭“内存完整性”并重启。

2. **拓扑识别**: 运行 `.\coreinfo64.exe -ht`，确定物理核与逻辑核的映射。例如：物理核 0 对应 CPU 0 和 CPU 1。

3. **电源设置**: 插上电源，将电源方案切换为“最佳性能”，以稳定 CPU 频率。

### 运行步骤

1. **编译程序**:
   
   在 `attacker/variant3_windows` 目录执行 `.\make.bat` 生成 `leak.exe`。
   
   在 `victim/userspace_linux_windows` 目录编译生成 `secret.exe`。

2. **启动攻击者 (Attacker)**:
   
   打开管理员权限 CMD，绑定至 CPU 0：
   
   `start /affinity 1 leak.exe`

3. **启动受害者 (Victim)**:
   
   打开另一个管理员权限 CMD，绑定至 CPU 1（同一物理核）：
   
   `start /affinity 2 secret.exe K`

4. **观察实验**: 保持后台低负载，观察 `leak.exe` 的直方图输出。

## 预期效果

### 理想状态 (易感 CPU)

当受害者加载 'K' 时，直方图中字符 'K' 对应的统计值应显著高于其他字符，形成明显的峰值。

A: (   0) 
B: (   0) 
C: (   0) 
D: (   0) 
E: (   1) 
F: (   0) 
G: (   2) 
H: (   0) 
I: (   0) 
J: (   0) 
K: (   0) 
L: (   0) 
M: (   0) 
N: (   0) 
O: (   0) 
P: (  12) 
Q: (   1) 
R: (   1) 
S: (   0) 
T: (   0) 
U: (   2) 
V: (   1) 
W: (   0) 
X: (1303) ############################################################
Y: (   0) 
Z: (   1) 

### 实际观测结果 (本次实验 i5-1235U)

![](C:\Users\hanyu.LAPTOP-2MUU7OUI\AppData\Roaming\marktext\images\2026-02-22-11-10-49-image.png)

i5-1235U 属于 **MDS_NO** 硬件，

- **`Hardware is vulnerable to MDS: False`**
  
  - **含义**：CPU 在硬件设计上不具备 MDS 漏洞（ZombieLoad 属于 MDS 家族）。

- **`MDSHardwareVulnerable: False`**
  
  - **含义**：第 12 代代处理器物理结构上不存在泄露路径。

- **`Hardware is vulnerable to rogue data cache load: False`**
  
  - **含义**：它同样免疫 Meltdown 漏洞。

由于 i5-1235U 硬件已声明 `Hardware is vulnerable to MDS: False`，实验结果表现为**全员高噪声**：

- 大部分字母（F-X）都出现了 800 多的计数。

- 没有产生针对 'K' 的特定峰值。

- **结论**: 实验证明了第 12 代代 CPU 硬件防御机制（如 `MDS_NO`）能有效拦截原始 ZombieLoad 攻击，攻击者仅能采样到微架构清理产生的随机噪声。

![](C:\Users\hanyu.LAPTOP-2MUU7OUI\AppData\Roaming\marktext\images\2026-02-22-12-04-01-屏幕截图%202026-02-22%20115250.png)
