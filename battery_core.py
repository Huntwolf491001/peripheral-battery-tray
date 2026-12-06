# -*- coding: utf-8 -*-
"""
battery_core.py —— 设备读取与持久化缓存

两款设备的私有协议（均已实证验证）：
1) 达尔优 AE6 V2（VID 0x260D / PID 0x1261，0xFF02 集合，17 字节报文）
   TX: 08 04 00*14 CS        CS = (0x55 - Σ[0..15]) & 0xFF
   RX: 08 04 ... L S ...     L=电量 S=状态
2) 狼途 T98（VID 0x1A2C / PID 0x8FFF，MI_00 0xFF02，64 字节帧）
   TX: AA 55 CC 33 0E 00... （Windows 缓冲区前置 0x00 作为 report ID）
   RX: AA 55 CC 33 0E <percent> <conn> ...
"""
import os
import json
import time
import ctypes
from ctypes import wintypes as wt

import hid

BASE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE, "config.json")
CACHE_PATH = os.path.join(BASE, "cache.json")

MAGIC = bytes([0xAA, 0x55, 0xCC, 0x33])


# ---------------------------------------------------------------- 唤醒机会
class _LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.UINT), ("dwTime", wt.DWORD)]


def user_idle_seconds():
    """系统距最后一次键鼠输入的秒数

    2.4G 鼠标休眠后接收器不再转发指令（实测等 3 秒也无应答），只有物理移动
    才会唤醒。所以轮询要挑「用户刚动过」的时刻发，否则注定失败。
    """
    try:
        info = _LASTINPUTINFO(ctypes.sizeof(_LASTINPUTINFO), 0)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
            return 0.0
        tick = ctypes.windll.kernel32.GetTickCount() & 0xFFFFFFFF
        return ((tick - info.dwTime) & 0xFFFFFFFF) / 1000.0
    except Exception:
        return 0.0


# ---------------------------------------------------------------- 配置 / 缓存

def load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path, data):
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except Exception:
        pass


def load_config():
    cfg = load_json(CONFIG_PATH, {})
    cfg.setdefault("poll_interval_sec", 180)
    cfg.setdefault("low_battery_threshold", 20)
    cfg.setdefault("devices", {})
    return cfg


# ---------------------------------------------------------------- 协议构造

def build_dareu(cmd, report_id=0x08):
    buf = bytearray(17)
    buf[0] = report_id
    buf[1] = cmd
    buf[16] = (0x55 - sum(buf[:16])) & 0xFF
    return bytes(buf)


def build_aa55(cmd, payload=b""):
    f = bytearray(64)
    f[0:4] = MAGIC
    f[4] = cmd
    f[5:5 + len(payload)] = payload
    return bytes(f)


# ---------------------------------------------------------------- 设备查找

def find_path(vid, pid, marker):
    try:
        for d in hid.enumerate(vid, pid):
            p = d["path"].decode("utf-8", "replace")
            if marker.lower() in p.lower():
                return d["path"]
    except Exception:
        pass
    return None


def drain(dev, read_len, rounds=12):
    for _ in range(rounds):
        try:
            if not dev.read(read_len, 5):
                return
        except Exception:
            return


# ---------------------------------------------------------------- 读取实现

def read_dareu(cfg, path):
    """达尔优 0xFF02 通道。返回 (level, extra) 或抛异常"""
    dev = hid.device()
    dev.open_path(path)
    try:
        drain(dev, cfg.get("read_len", 64))
        dev.write(build_dareu(cfg.get("command", 0x04), cfg.get("report_id", 0x08)))
        deadline = time.time() + cfg.get("timeout_ms", 400) / 1000.0
        while time.time() < deadline:
            raw = dev.read(cfg.get("read_len", 64), 120)
            if not raw:
                continue
            b = bytes(raw)
            if len(b) < 9:
                continue
            # 首字节为 report ID，次字节为命令回显；0x0A 是心跳通知，需跳过
            if b[1] != cfg.get("command", 0x04):
                continue
            level = b[1 + cfg.get("level_offset", 5)]
            status = b[1 + 6]
            # 报文第 8~9 字节是电芯电压（大端，毫伏）。固件报的百分比在满电附近
            # 会锁死在 100，只有电压还在跟着实际电量走。
            # 显式加括号：三元表达式优先级低于 |，不加括号要靠隐式优先级才正确。
            # 上面已保证 len(b) >= 9，这里再确认 b[9] 可读（实际报文 17 字节，不会触发）。
            mv = ((b[1 + 7] << 8) | b[1 + 8]) if len(b) >= 11 else 0
            return level, {"status": status, "charging": status != 0, "mv": mv}
    finally:
        dev.close()
    raise TimeoutError("no reply")


def read_aa55(cfg, path):
    """狼途 64 字节帧通道。返回 (level, extra) 或抛异常"""
    dev = hid.device()
    dev.open_path(path)
    try:
        drain(dev, cfg.get("read_len", 65))
        # 描述符未使用 report ID，Windows 侧首字节补 0x00
        dev.write(b"\x00" + build_aa55(cfg.get("command", 0x0E)))
        deadline = time.time() + cfg.get("timeout_ms", 400) / 1000.0
        while time.time() < deadline:
            raw = dev.read(cfg.get("read_len", 65), 120)
            if not raw:
                continue
            b = bytes(raw)
            pos = b.find(MAGIC, 0, 4)
            if pos < 0:
                continue
            f = b[pos:]
            if len(f) < 7 or f[4] != cfg.get("command", 0x0E):
                continue
            level = f[cfg.get("level_offset", 5)]
            # 狼途协议第 6 字节是连接/模式标志，没有充电位
            return level, {"conn": f[cfg.get("conn_offset", 6)], "charging": False}
    finally:
        dev.close()
    raise TimeoutError("no reply")


READERS = {"dareu_jm": read_dareu, "aa55cc33": read_aa55}

# 蓝牙耳机不走 HID：Windows 通过 HFP 拿到电量后写进设备节点属性，
# 由 bt_headset.py 用 SetupAPI 读出来。详见该模块顶部注释。
BT_PROTOCOL = "bt_headset"


def refresh_headset(state, full_cfg):
    """读取蓝牙耳机电量。返回是否成功

    与 HID 设备的关键差别：
    - 没有「接收器」概念，读不到就是耳机没连上（Windows 只在连接态写这个属性）。
    - Windows 给的就是最终百分比，没有电压、不需要换算，也没有充电标志。
    """
    try:
        import bt_headset
        found = bt_headset.read_headsets()
    except Exception:
        state.ok = False
        state.reason = "蓝牙读取异常"
        return False

    mac = str(state.cfg.get("mac", "")).upper().replace(":", "").replace("-", "")
    info = found.get(mac) if mac else (next(iter(found.values())) if found else None)
    if not info or info.get("battery") is None:
        state.ok = False
        state.reason = "未连接" if not found else "该耳机无电量数据"
        return False

    level = int(info["battery"])
    # 与 HID 设备同一条底线：绝不显示 0%（Windows 在耳机彻底没电时会报 0）
    if not (1 <= level <= 100):
        state.ok = False
        state.reason = "无效读数"
        return False

    state.value = level
    state.raw = level
    state.dev_level = level
    state.charging = False
    state.ts = time.time()
    state.ok = True
    state.reason = ""
    state.extra = {"name": info.get("name", "")}
    return True


# ---------------------------------------------------------------- 电量平滑
# 达尔优固件的电量字段会在相邻档位之间抖动：实测充电时 95 / 100 每 3~4 次交替
# 一组，而同期电压恒定在 4.199V —— 说明是固件在抖，不是真实变化。
#
# 不能用指数平滑：平滑对「缓慢爬升」有固有滞后（充电时会一直落后几度）。
# 这里按「方向 + 幅度」判定：
#   ±1 点的细微漂移        -> 直接跟（吸收噪声，不产生滞后）
#   ≥10 点的变化           -> 一定是真的，直接采纳
#   顺势的 2~9 点变化      -> 直接跟（充电上升 / 放电下降）
#   反向的 2~9 点变化      -> 判为固件抖动，按住不动
# 按住超过 HOLD_ESCAPE 次仍不回头，则认为是真的（防止充电标志异常把数值锁死）。
BAND_FOLLOW = 1
BIG_JUMP = 10
HOLD_ESCAPE = 8

# 超过这个时长没有新读数才压暗（设备休眠一分钟就睡，3 分钟没刷新是常态）
DIM_AFTER_SEC = 3 * 3600


# ---------------------------------------------------------------- 电压估算电量
# 单节锂电「静置电压 → 电量」分段表。用它的原因：达尔优固件的百分比在满电附近
# 会锁死（实测 4140 mV 仍报 100，而 4185 mV 报 95、4199 mV 报 100 —— 前两点与
# 本表完全吻合），只有电压还在跟着实际电量走。
SOC_CURVE = [
    (4.20, 100), (4.15, 96), (4.10, 92), (4.05, 88), (4.00, 83),
    (3.95, 78), (3.90, 73), (3.85, 67), (3.80, 60), (3.75, 52),
    (3.70, 43), (3.65, 33), (3.60, 23), (3.55, 14), (3.50, 8),
    (3.40, 3), (3.30, 1),
]


def soc_from_mv(mv):
    """毫伏 → 电量百分比（分段线性插值）"""
    if not mv:
        return None
    if mv >= SOC_CURVE[0][0] * 1000:
        return 100
    if mv <= SOC_CURVE[-1][0] * 1000:
        return 1
    v = mv / 1000.0
    for (v1, p1), (v2, p2) in zip(SOC_CURVE, SOC_CURVE[1:]):
        if v2 <= v <= v1:
            return int(round(p2 + (p1 - p2) * (v - v2) / (v1 - v2)))
    return 1


def pick_level(dev_level, mv, charging, on_battery):
    """决定该显示哪个电量

    - 电池态：用电压换算。设备自己的百分比在满电附近会锁死（实测 4140 mV 仍报
      100%），电压才是还在跟着电量走的信号。
    - 充电态：充电器把电压顶到 4.2 V、设备也报得偏高，两者都不可信；沿用拔线前
      的估计，只有设备明确报 100% 才认为充满。
    """
    if charging:
        if dev_level >= 100:
            return 100
        return on_battery if on_battery is not None else dev_level
    est = soc_from_mv(mv)
    return est if est is not None else dev_level


def smooth_level(state, level, charging=False):
    """把一次原始读数并进 state，返回应显示的电量"""
    raw = int(level)
    state.raw = raw

    if state.value is None:
        state.value = raw
        state.hold = 0
        return state.value

    d = raw - state.value
    natural = (d > 0) if charging else (d < 0)

    if abs(d) <= BAND_FOLLOW or abs(d) >= BIG_JUMP or natural:
        state.value = raw
        state.hold = 0
    else:
        state.hold += 1
        if state.hold >= HOLD_ESCAPE:
            state.value = raw
            state.hold = 0
    return state.value


# ---------------------------------------------------------------- 状态与缓存

class DeviceState:
    """单个设备的「最后有效值 + 本次读取结果」"""

    def __init__(self, key, cfg, cache_entry):
        self.key = key
        self.cfg = cfg
        self.label = cfg.get("label", key)
        self.value = None
        self.raw = None        # 喂给滤波器的候选值
        self.dev_level = None  # 设备自己报的百分比（原样）
        self.mv = None         # 最近一次电压（毫伏）
        self.mv_smooth = None  # 电压平滑值，避免负载瞬时压降让数字乱跳
        self.on_battery = None # 电池态的电量估计，充电时回显它（设备在充电时读数偏高）
        self.hold = 0          # 连续被判定为抖动的次数
        self.ts = 0.0          # 最后一次「有效」读取的时间
        self.ok = False        # 本轮是否读到有效值
        self.charging = False  # 设备是否在充电（仅达尔优有该标志）
        self.reason = "等待首次读取"
        if cache_entry:
            v = cache_entry.get("value")
            if isinstance(v, int) and 1 <= v <= 100:
                self.value = v
                self.ts = float(cache_entry.get("ts") or 0)
            h = cache_entry.get("hold")
            if isinstance(h, int) and h >= 0:
                self.hold = h
            ms = cache_entry.get("mv_smooth")
            if isinstance(ms, (int, float)) and ms > 0:
                self.mv_smooth = float(ms)
            ob = cache_entry.get("on_battery")
            if isinstance(ob, int) and 1 <= ob <= 100:
                self.on_battery = ob

    def to_cache(self):
        return {"value": self.value, "ts": self.ts, "hold": self.hold,
                "mv_smooth": round(self.mv_smooth, 1) if self.mv_smooth else None,
                "on_battery": self.on_battery}

    @property
    def stale(self):
        """本次未取到有效值，但仍有历史值可显示"""
        return (not self.ok) and self.value is not None

    @property
    def age(self):
        """距离最后一次有效读数的秒数"""
        return (time.time() - self.ts) if self.ts else float("inf")

    @property
    def dim(self):
        """是否把整条显示压暗

        设备休眠是常态（2.4G 鼠标闲置一分钟就睡，睡了就不应答），此时读数依然
        有效，不该整条发灰——那会让界面看起来像坏了。只有「数值真的很旧」或
        「接收器不见了」才压暗。
        """
        if self.value is None:
            return False
        return self.age > DIM_AFTER_SEC or self.reason == "未检测到接收器"


def refresh_device(state: DeviceState, full_cfg):
    """读取单个设备并只在 1~100 时更新内存值；返回是否成功"""
    cfg = state.cfg
    if cfg.get("protocol") == BT_PROTOCOL:
        return refresh_headset(state, full_cfg)
    reader = READERS.get(cfg.get("protocol"))
    if not reader:
        state.ok = False
        state.reason = "协议未配置"
        return False

    path = find_path(cfg.get("vendor_id"), cfg.get("product_id"), cfg.get("path_marker", ""))
    if not path:
        state.ok = False
        state.reason = "未检测到接收器"
        return False

    # 2.4G 设备在浅休眠时偶尔漏掉一帧，失败后立即重试一次再判定
    level = extra = None
    last_exc = None
    for attempt in (0, 1):
        try:
            level, extra = reader(cfg, path)
            last_exc = None
            break
        except Exception as e:
            last_exc = e
            if attempt == 0:
                import time as _t
                _t.sleep(1.2)
    if last_exc is not None:
        state.ok = False
        state.reason = "休眠/无应答" if isinstance(last_exc, TimeoutError) else "读取异常"
        return False

    if not isinstance(level, int) or not (1 <= level <= 100):
        # 明确拒绝 0 与越界值：绝不让 UI 显示 0%
        state.ok = False
        state.reason = "无效读数"
        return False

    state.charging = bool((extra or {}).get("charging"))
    state.dev_level = level
    candidate = level
    mv = (extra or {}).get("mv") or 0

    if mv:
        state.mv = int(mv)
        # 鼠标在动的时候电芯会被负载拉低几十毫伏，不平滑会让数字跟着抖
        state.mv_smooth = (float(mv) if state.mv_smooth is None
                           else state.mv_smooth + 0.2 * (mv - state.mv_smooth))

    candidate = pick_level(level, state.mv_smooth, state.charging, state.on_battery)
    if not state.charging:
        state.on_battery = candidate

    smooth_level(state, candidate, state.charging)
    state.ts = time.time()
    state.ok = True
    state.reason = ""
    state.extra = extra
    return True


def refresh_all(states, full_cfg):
    results = {}
    for key, st in states.items():
        results[key] = refresh_device(st, full_cfg)
    # 只要有一台读到有效值就落盘
    if any(results.values()):
        save_json(CACHE_PATH, {k: s.to_cache() for k, s in states.items()})
    return results
