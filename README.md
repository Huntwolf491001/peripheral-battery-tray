# Peripheral Battery Tray

> Windows 任务栏常驻工具：实时显示 2.4G 无线鼠标、键盘与蓝牙耳机的剩余电量，无需厂商驱动后台驻留。

![任务栏字条效果](docs/preview.png)

![Python 3.12](https://img.shields.io/badge/Python-3.12-blue?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D4?logo=windows&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green.svg)

本项目为 **达尔优 AE6 V2** 鼠标、**狼途 T98** 键盘与蓝牙耳机（如 **EDIFIER W820NB**）提供轻量级的
电量显示方案。两款 2.4G 设备的私有 HID 协议均已通过抓包与实机验证，蓝牙耳机则直接读取 Windows
写入设备节点的电量属性；相关逆向结论完整记录在本文档中，可作为同类设备适配的参考。

## ✨ 特性

- **双显示模式**：默认为任务栏字条（`鼠标图标 95%　键盘图标 41%　耳机图标 100%`），可切换为传统托盘数字图标
- **电压换算电量**：针对达尔优固件百分比锁死问题，改用电芯电压按锂电池曲线换算，读数更准确
- **蓝牙耳机支持**：不装厂商 App，直接读 Windows 设备属性里由 HFP 上报的电量
- **休眠友好**：设备休眠时保留最后一次有效电量，不归零、不变灰；Tooltip 标注"(休眠中)"
- **全屏避让**：检测到全屏游戏时自动隐藏字条，退出全屏后恢复
- **细节打磨**：深色右键菜单、DPI 感知、悬停泛白、低电量柔和红、充电闪电标识
- **开机自启**：写入当前用户 `Run` 注册表项，无需管理员权限
- **低占用**：5 秒轮询，仅在状态变化时写日志，空闲时几乎无感知

## 📱 支持设备

| 设备 | VID:PID | 协议通道 | 电量来源 | 充电检测 |
|---|---|---|---|---|
| 达尔优 AE6 V2（鼠标，nRF54L15） | `260D:1261` | HID `col05`，17 字节 | 电压换算（含设备百分比对照） | ✅ 状态位 `r[7]` |
| 狼途 T98（键盘） | `1A2C:8FFF` | HID `mi_00`，64 字节 | 设备百分比 `r[5]` | ❌ 协议无此字段 |
| 蓝牙耳机（EDIFIER W820NB、iQOO TWS 2 等） | — | 蓝牙 HFP，设备节点属性 | Windows 写入的 `DEVPKEY` 百分比 | ❌ 系统不提供 |

其他使用相同接收器芯片方案的设备，可能通过修改 `config.json` 的 VID/PID 与协议参数直接适配；
蓝牙耳机只需在配置里填 MAC（留空则自动取第一副读到的耳机）。

## 🚀 快速开始

### 环境要求

- Windows 10 / 11
- Python 3.9+（推荐 3.12）
- 依赖：`hidapi`、`pystray`、`Pillow`、`numpy`

### 安装

```powershell
git clone https://github.com/Huntwolf491001/peripheral-battery-tray.git
cd peripheral-battery-tray
pip install -r requirements.txt
```

也可以直接双击 `启动.bat`：脚本会自动检测并安装缺失依赖，然后以 `pythonw` 无黑框启动。

### 使用

| 操作 | 效果 |
|---|---|
| 双击 `启动.bat` | 启动并常驻；首次运行自动安装依赖 |
| 左键单击字条 | 立即刷新电量 |
| 右键菜单 | 立即刷新 / 开机自启动（带勾选状态）/ 位置（贴通知区域、居中、靠左）/ 退出 |
| 托盘图标模式 | 将 `config.json` 的 `display_mode` 改为 `tray`；字条模式异常时会自动回退 |

## ⚙️ 配置

所有可调参数位于 `config.json`：

| 字段 | 默认值 | 说明 |
|---|---|---|
| `poll_interval_sec` | `5` | 轮询间隔（秒），代码下限 5 |
| `low_battery_threshold` | `20` | 低于该值显示柔和红色 |
| `display_mode` | `strip` | `strip`（任务栏字条）或 `tray`（托盘图标） |
| `strip_align` | `tray` | 字条位置：`tray` / `center` / `left` |
| `hide_on_fullscreen` | `true` | 全屏游戏时自动隐藏字条 |
| `active_idle_gate_sec` | `0` | 最近多少秒内有键鼠输入算"人在用"，用于活动补采；`0` 为关闭 |
| `active_poll_gap_sec` | `45` | 活动窗口内的补采间隔（关闭时不生效） |
| `devices.*` | — | 各设备的 VID/PID、路径关键字、协议类型、命令字与字节偏移 |
| `devices.*.kind` | 按 key 推断 | 字形类型：`mouse` / `keyboard` / `headset` |
| `devices.headset.mac` | — | 蓝牙耳机 MAC（`C8:24:78:F5:09:0D` 或无分隔写法）；留空则取第一副读到的耳机 |

更换设备或固件后若读数异常，可使用 `_诊断脚本/probe_query.py`、`probe_langtu.py` 复核协议，
再修改配置中的命令字与字节偏移，无需改动代码。

## 📁 项目结构

| 文件 | 作用 |
|---|---|
| `tray.pyw` | 主程序：显示模式、菜单、轮询线程、单实例锁、DPI 感知 |
| `strip.py` | 任务栏字条：置顶分层窗口、逐像素 alpha、全屏避让、跟随任务栏 |
| `battery_core.py` | 协议构造与解析、设备查找、持久化缓存、电量换算与防归零 |
| `bt_headset.py` | 蓝牙耳机电量：用 SetupAPI 读设备节点上的 `DEVPKEY` |
| `icons.py` | 托盘图标渲染：系统 Fluent 字形 + 电量数字 |
| `config.json` | 运行参数配置 |
| `scan_hid.py` | HID 接口枚举工具（逆向第一步） |
| `_诊断脚本/` | 协议探测与取证脚本（`dump_caps`、`probe_*` 等） |
| `test_*.py` | 单元测试：缓存保护、抖动抑制、电量来源、轮询触发 |
| `启动.bat` | 一键启动脚本 |

运行时生成的 `cache.json`（最后有效电量）与 `battery_tray.log` 不会公开，程序会自动维护。

## 🔬 协议细节

两款接收器的私有协议均经过**实证确认**，非猜测。

### 达尔优 AE6 V2 — VID `0x260D` / PID `0x1261`

来源：官方网页驱动 `https://dr.dareu.com/js/device/jmdevice.js`（未压缩源码）。
通道：HID 集合 `UsagePage 0xFF02 / Usage 0x0002`，即设备路径含 `col05` 的接口，17 字节输入/输出。

```
TX（17 字节）: 08 04 00 00 00 00 00 00 00 00 00 00 00 00 00 00 CS
   08 = report ID, 04 = 查询电量命令
   CS = (0x55 - sum(buf[0..15])) & 0xFF

RX（17 字节）: 08 04 00 00 00 02 5F 01 10 59 ... CS
   RX[6] = 电量（0x5F = 95）
   RX[7] = 状态位（0 = 未充电，非 0 = 充电中）
   RX[8..9] = 电芯电压，大端毫伏（0x1059 = 4185 mV）
```

旁证：设备静置时每秒推送心跳 `08 0A 00 00 00 0A 40 ... F9`，`0x0A` 为通知类报文需跳过；
其校验字节 `F9` 同样满足上式（Σ=92，85−92=−7→0xF9），验证了校验算法。

### 狼途 T98 — VID `0x1A2C` / PID `0x8FFF`

来源：同芯片方案（同为 `1A2C:8FFF` 2.4G 接收器）的公开逆向文档
`github.com/NotAProton/ak820-go-drivers/PROTOCOL.md`。
通道：接口 0 的 `UsagePage 0xFF02` 集合（路径含 `mi_00`），64 字节帧、无 report ID。

```
TX（64 字节）: AA 55 CC 33 | 0E | 00 ...
   AA 55 CC 33 = 魔数，0E = 查询电量
   经 hidapi 写入时需前置 0x00 作为 report ID，凑满 65 字节

RX（64 字节）: AA 55 CC 33 | 0E | 16 | 01 ...
   [5] = 电量（0x16 = 22）
   [6] = 连接标志
```

固件也会主动推送同格式报文，因此除轮询外亦可被动接收。

### 蓝牙耳机 —— 设备节点属性 `DEVPKEY`

蓝牙耳机既不是 HID，也不是 BLE 设备，鼠标/键盘那套协议完全用不上。排查过程与结论：

| 尝试的路径 | 结果 |
|---|---|
| WinRT 标准电量键 `{A35996AB-11CF-4935-8B61-A6761081ECDF} 19` | 四种 `DeviceInformationKind`（AssociationEndpoint / Device / DeviceInterface / DeviceInterfaceClass）加 watcher，全部返回 `None` |
| BLE GATT Battery Service `0x180F` / Characteristic `0x2A19` | iQOO TWS 2 有 16 个 GATT 服务但**没有** `0x180F`；EDIFIER W820NB 是纯经典蓝牙，压根没有 BLE 对象 |
| 注册表 `HKLM\SYSTEM\CurrentControlSet\Enum\BTHENUM\...\Properties` | `WinError 5`，该子键需要管理员权限 |
| **SetupAPI 设备属性（本文方案）** | ✅ 读到 100，与"设置 → 蓝牙"详情页一致 |

Windows 自己是通过 **HFP（Hands-Free Profile，UUID `0x111E`）** 的电池指示拿到电量的，
并把它写进该设备的设备节点属性：

```
DEVPKEY  {104EA319-6EE2-4701-BD47-8DDBF425BBE5}  pid = 2   (UINT32, 0~100)
挂在      BTHENUM\{0000111E-...}_VID&...&<MAC>_C00000000   （名称形如 "xxx Hands-Free AG"）
```

`bt_headset.py` 的做法：枚举全部在线设备节点（`DIGCF_ALLCLASSES | DIGCF_PRESENT`），
逐个读上述属性；**读到属性即代表耳机已连接**——实测 iQOO TWS 2 断开时该属性不存在，
连上后立刻出现，同时 `BTHHFENUM\BTHHFPAUDIO` 音频节点也一并出现。

几个实现上的坑：

- **不需要管理员权限**。注册表那条路要提权，SetupAPI 这条不用。
- **`RequiredSize` 不可信**：`SetupDiGetDevicePropertyW` 成功时它会填 `1` 而不是 `4`，
  只能认返回值与 `PropertyType`，不能拿它做长度校验。
- **MAC 提取要防误判**：实例 ID 里 GUID 末段（如 `00805F9B34FB`）恰好也是 12 位十六进制，
  正则必须要求 MAC 被 `_ & \` 包围。
- **系统不提供充电状态**，所以耳机条目永远不显示闪电标识。

## 🧠 关键设计决策

### 为什么用电压而不是设备百分比

实测达尔优固件的百分比字段在满电附近会锁死：

| 电压 | 设备自报 | 静置电压推算 |
|---|---|---|
| 4199 mV（充电中） | 100% | 100% |
| 4185 mV（充电中） | 95% | 96% |
| 4140 mV（已拔线） | **100%** | 95% |
| 4122 mV（已拔线） | **100%** | 92% |

电压是唯一还在跟随电量变化的信号，因此：

- **电池态**：按单节锂电静置曲线换算（`SOC_CURVE`，4.20 V=100% / 3.30 V=1%，分段线性），
  电压先做系数 0.2 的平滑以吸收负载瞬时压降；
- **充电态**：充电器会顶高电压、设备自报也偏高，两者均不可信。沿用拔线前的估计，
  只有设备明确报 100% 才认为充满（与 ferloom 的 `shown_level()` 同思路）；
- **无电压字段的设备**（如狼途键盘）：直接使用设备百分比。

Tooltip 会显示换算依据，例如 `95% (4.14V，设备 100%)`。

### 休眠与容错

2.4G 外设静置数分钟后进入深度休眠，此时查询常超时。处理策略：

1. **只认 1~100**：0、越界值、超时、异常一律丢弃，不写入内存值与 `cache.json`
2. **保留上次有效值**：继续显示历史电量，Tooltip 追加 `(休眠中)`，绝不出现 `0%`
3. **冷启动不闪 0**：启动时先读 `cache.json` 渲染，再发起首次查询
4. **异常不外抛**：轮询线程整体 `try/except`，单次失败只记日志，进程不退出
5. **不误判发灰**：仅当数据超过 3 小时未更新或接收器消失时才压暗，休眠本身不算故障

关于"软件唤醒鼠标"：实测连发 6 次查询、每次等待 3 秒均无应答 —— 休眠发生在鼠标端，
接收器不再转发厂商指令，只有物理移动能唤醒。合成鼠标事件（`SendInput`）对物理设备无效。

### 电量抖动抑制

达尔优固件电量字段会在相邻档位间抖动：充电时 `r[6]` 在 **95 / 100** 之间成串交替，
而同期电压恒定为 4199 mV。`smooth_level()` 按"方向 + 幅度"判定，不使用指数平滑
（平滑对缓慢爬升有固有滞后）：

| 本次读数与显示值之差 | 处理 |
|---|---|
| ≤ 1 点 | 直接跟（吸收噪声，零滞后） |
| ≥ 10 点 | 一定是真的，直接采纳 |
| 顺势的 2~9 点 | 直接跟 |
| 反向的 2~9 点 | 判为抖动，按住不动 |
| 连续按住 8 次仍不回头 | 视为真实变化 |

## 🧪 测试

五个测试均**不依赖真实硬件**（HID 枚举、读取函数与蓝牙扫描都已打桩），可独立运行；
失败时以非零退出码返回，可直接接入 CI。

```powershell
python test_cache_guard.py     # 防归零：0 / 超时 / 越界值不覆盖有效值
python test_smoothing.py       # 抖动抑制：95/100 交替时不动，真实变化逐点跟随
python test_level_source.py    # 电量来源：曲线单调、电池态用电压、充电态保持估计
python test_poll_gate.py       # 轮询触发：手动刷新必触发、空闲不补采
python test_bt_headset.py      # 蓝牙耳机：MAC 解析、名称清理、未连接/无效读数/异常分支
```

## ⚠️ 已知限制

1. **系统托盘可见性**：Windows 11 默认将新图标放入"隐藏图标"溢出区。若未显示，
   可从溢出区拖到任务栏，或在"设置 → 个性化 → 任务栏 → 其他系统托盘图标"中开启。
2. **休眠期读数非实时**：鼠标闲置约一分钟即休眠，读到旧值是常态。数据不超过 3 小时不会压暗，
   通过 Tooltip 的 `(休眠中)` 与更新时间说明新鲜度。
3. **同型号多设备**：按 VID/PID + 路径关键字匹配，会命中最先枚举到的一台接收器。
4. **蓝牙耳机依赖系统上报**：电量来自 Windows 通过 HFP 收到的电池指示。耳机不支持 HFP 电池指示、
   或厂商改用私有协议时读不到（表现为"未连接"）。系统不提供充电状态，耳机条目不显示闪电。
5. **仅支持 Windows**：依赖 Win32 API（分层窗口、任务栏定位、注册表自启、SetupAPI 等）。

## 📄 许可证

[MIT](LICENSE) © 2026 shoudong

## 🙏 参考

- BatteryHub：任务栏窗口嵌入与 z-order 方案参考
- [ak820-go-drivers](https://github.com/NotAProton/ak820-go-drivers)：狼途/黑吉 VID `1A2C:8FFF` 接收器协议
- 达尔优官方网页驱动 `dr.dareu.com`：AE6 协议构造依据
