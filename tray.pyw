# -*- coding: utf-8 -*-
"""
tray.pyw —— 外设电量托盘（达尔优 AE6 V2 + 狼途 T98）

设计要点：
1. 默认在任务栏显示一条「设备图标 + 电量」字条（display_mode=strip）；
   字条创建失败时回退为两个独立托盘图标。<20% 变红，充电时显示闪电。
2. 默认每 5 秒轮询一次（poll_interval_sec）；读不到（休眠/超时/返回 0）时
   保留上次有效值，Tooltip 标注“休眠中”，绝不显示 0%。
3. 右键菜单：立即刷新 / 开机自启动 / 位置 / 退出。
4. 前台窗口铺满屏幕（全屏游戏）时自动隐藏字条，退出全屏后恢复。
5. 单实例运行，日志与缓存落盘，异常不退出。
"""
import os
import sys
import time
import ctypes
import logging
import threading

import pystray
from pystray import Menu, MenuItem

import battery_core as bc
import icons
from strip import Strip

BASE = os.path.dirname(os.path.abspath(__file__))
LOG_PATH = os.path.join(BASE, "battery_tray.log")
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "PeripheralBatteryTray"

log = logging.getLogger("tray")


# ---------------------------------------------------------------- 基础设施

def enable_dpi_awareness():
    """声明 DPI 感知，否则 GetDpiForSystem 永远返回 96，图标会被系统放大发虚"""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)   # PER_MONITOR_DPI_AWARE
        return
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def setup_logging():
    try:
        if os.path.exists(LOG_PATH) and os.path.getsize(LOG_PATH) > 512 * 1024:
            os.replace(LOG_PATH, LOG_PATH + ".old")
    except Exception:
        pass
    logging.basicConfig(
        filename=LOG_PATH,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        encoding="utf-8",
    )


def single_instance():
    """命名互斥体，避免重复启动产生多个托盘图标"""
    handle = ctypes.windll.kernel32.CreateMutexW(None, False, "Global\\PeripheralBatteryTray_AE6_T98")
    if not handle:
        return True
    return ctypes.windll.kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS


def enable_dark_menus():
    """让 Win32 弹出菜单跟随系统深色主题（uxtheme 未公开序号 135/136）"""
    try:
        ux = ctypes.WinDLL("uxtheme.dll")
        set_mode = ux[135]
        set_mode.restype = ctypes.c_int
        set_mode.argtypes = [ctypes.c_int]
        set_mode(2)          # 2 = ForceDark
        ux[136]()            # FlushMenuThemes
    except Exception as e:
        log.debug("深色菜单不可用: %s", e)


def pythonw_path():
    exe = sys.executable
    cand = os.path.join(os.path.dirname(exe), "pythonw.exe")
    if os.path.exists(cand):
        return cand
    return exe


def autostart_enabled():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            v, _ = winreg.QueryValueEx(k, RUN_NAME)
            return bool(v)
    except Exception:
        return False


def set_autostart(enable):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if enable:
                cmd = f'"{pythonw_path()}" "{os.path.join(BASE, "tray.pyw")}"'
                winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, cmd)
                log.info("已启用开机自启动: %s", cmd)
            else:
                try:
                    winreg.DeleteValue(k, RUN_NAME)
                except FileNotFoundError:
                    pass
                log.info("已关闭开机自启动")
        return True
    except Exception as e:
        log.warning("设置自启动失败: %s", e)
        return False


# ---------------------------------------------------------------- 应用状态

class App:
    def __init__(self):
        self.cfg = bc.load_config()
        self.interval = max(5, int(self.cfg.get("poll_interval_sec", 5)))
        self.low = int(self.cfg.get("low_battery_threshold", 20))
        # 设备醒着的窗口：最近 active_gate 秒内有过键鼠输入，就多补一次
        self.active_gate = max(0, int(self.cfg.get("active_idle_gate_sec", 30)))
        self.active_gap = max(10, int(self.cfg.get("active_poll_gap_sec", 45)))
        cache = bc.load_json(bc.CACHE_PATH, {})

        self.states = {}
        for key, dcfg in self.cfg.get("devices", {}).items():
            self.states[key] = bc.DeviceState(key, dcfg, cache.get(key))

        self.mode = str(self.cfg.get("display_mode", "strip")).lower()
        self.strip = None
        self.refresh_event = threading.Event()
        self.stop_event = threading.Event()
        self._last_log = {}
        self.force_poll = False
        self.icons = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------ 展示

    def kind_of(self, key):
        """设备字形类型：优先取配置里的 kind，否则按 key 猜"""
        kind = str(self.cfg.get("devices", {}).get(key, {}).get("kind", "")).lower()
        if kind:
            return kind
        return "mouse" if key == "mouse" else "keyboard"

    def tooltip(self):
        lines = []
        for key, st in self.states.items():
            if st.value is None:
                line = f"{st.label}: 读取中…"
            else:
                line = f"{st.label}: {st.value}%"
                # 电量由电压换算而来时，把电压一并给出，便于核对
                if st.mv:
                    bits = [f"{st.mv / 1000:.2f}V"]
                    if st.dev_level is not None and abs(st.dev_level - st.value) >= 3:
                        bits.append(f"设备 {st.dev_level}%")
                    line += " (" + "，".join(bits) + ")"
                if st.charging:
                    line += " 充电中"
                if st.stale:
                    line += " (休眠中)"
            lines.append(line)
        ts = max((s.ts for s in self.states.values()), default=0)
        if ts:
            lines.append(time.strftime("更新 %m-%d %H:%M", time.localtime(ts)))
        else:
            lines.append("尚未取得有效读数")
        return "\r\n".join(lines)

    def apply_icons(self):
        with self._lock:
            if self.strip is not None:
                items = []
                for key, st in self.states.items():
                    items.append((self.kind_of(key),
                                  st.value if st.value is not None else "--",
                                  st.value is not None and st.value < self.low,
                                  st.dim,
                                  bool(st.charging) and not st.stale))
                try:
                    self.strip.update(items)
                except Exception as e:
                    log.warning("字条刷新失败: %s", e)
                return
            for key, st in self.states.items():
                icon = self.icons.get(key)
                if icon is None:
                    continue
                img = icons.render(st.value, self.kind_of(key),
                                   low_threshold=self.low, dim=st.dim)
                icon.icon = img
                icon.title = self.tooltip()

    # ------------------------------------------------------------ 轮询

    def poll_once(self):
        results = bc.refresh_all(self.states, self.cfg)
        for key, ok in results.items():
            st = self.states[key]
            if not ok:
                # 只在「由成功转失败」或原因变化时记一行，避免 45 秒补采刷屏
                if self._last_log.get(key) != (False, st.reason):
                    log.info("%s -> 失败 (%s)", key, st.reason or "ok")
                    self._last_log[key] = (False, st.reason)
                continue

            # 显示值可能与设备自报不同（电压换算），把依据一并记录
            bits = []
            if st.mv:
                bits.append(f"{st.mv / 1000:.2f}V")
            if st.dev_level is not None and st.dev_level != st.value:
                bits.append(f"设备 {st.dev_level}%")
            if st.charging:
                bits.append("充电中")
            extra = (" (" + ", ".join(bits) + ")") if bits else ""
            if self._last_log.get(key) != (True, st.value):
                log.info("%s -> %s%s", key, st.value, extra)
                self._last_log[key] = (True, st.value)
        self.apply_icons()

    def should_poll(self, now, last_poll, last_active_poll):
        """本轮是否该发起读取（固定间隔 / 手动刷新 / 设备醒着的窗口）"""
        if self.force_poll:
            self.force_poll = False
            return True
        if now - last_poll >= self.interval:
            return True
        if (self.active_gate > 0
                and now - last_active_poll >= self.active_gap
                and bc.user_idle_seconds() <= self.active_gate
                and any(now - st.ts >= self.active_gap for st in self.states.values())):
            return True
        return False

    def worker(self):
        """轮询线程

        2.4G 鼠标闲置约一分钟就休眠，休眠后接收器不再转发指令（实测死等 3 秒
        也无应答），只有物理移动才唤醒。所以除了固定间隔，还要在「用户刚动过
        键鼠」时补一次——那才是设备醒着的窗口。
        """
        last_poll = 0.0
        last_active_poll = 0.0
        while not self.stop_event.is_set():
            now = time.time()
            polled = False
            if self.should_poll(now, last_poll, last_active_poll):
                polled = True
                started = now
                try:
                    self.poll_once()
                except Exception as e:
                    log.exception("轮询异常: %s", e)
                now = time.time()
                last_poll = started
                if bc.user_idle_seconds() <= max(self.active_gate, 1):
                    last_active_poll = now

            tick = 1.0 if self.active_gate > 0 else self.interval
            # 从本轮开始算周期，而不是读取完成后再等：休眠读取耗时也不会把
            # 5 秒间隔拖成 7 秒。
            wait = max(0.2, tick - (time.time() - started)) if polled else tick
            self.refresh_event.wait(wait)
            self.refresh_event.clear()

    # ------------------------------------------------------------ 菜单动作

    def on_refresh(self, icon=None, item=None):
        log.info("手动刷新")
        self.force_poll = True
        self.refresh_event.set()

    def on_set_align(self, align):
        self.cfg["strip_align"] = align
        bc.save_json(bc.CONFIG_PATH, self.cfg)
        log.info("字条位置: %s", align)

    def on_toggle_autostart(self, icon=None, item=None):
        set_autostart(not autostart_enabled())
        # 触发菜单重建，让勾选状态即时刷新
        for i in self.icons.values():
            try:
                i.update_menu()
            except Exception:
                pass

    def on_quit(self, icon=None, item=None):
        log.info("退出")
        self.stop_event.set()
        if self.strip is not None:
            try:
                self.strip.stop()
            except Exception:
                pass
        for i in list(self.icons.values()):
            try:
                i.stop()
            except Exception:
                pass

    def make_menu(self):
        return Menu(
            MenuItem("立即刷新电量", self.on_refresh, default=True),
            Menu.SEPARATOR,
            MenuItem("开机自启动", self.on_toggle_autostart,
                     checked=lambda item: autostart_enabled()),
            Menu.SEPARATOR,
            MenuItem("退出", self.on_quit),
        )

    # ------------------------------------------------------------ 启动

    def run(self):
        if self.mode == "strip":
            try:
                self.strip = Strip(
                    on_refresh=self.on_refresh,
                    on_toggle_startup=self.on_toggle_autostart,
                    on_exit=self.on_quit,
                    is_startup=autostart_enabled,
                    gap=int(self.cfg.get("strip_gap", 6)),
                    align=str(self.cfg.get("strip_align", "tray")),
                    hide_on_fullscreen=bool(self.cfg.get("hide_on_fullscreen", True)),
                )
                self.strip.on_set_align = self.on_set_align
                if self.strip.create():
                    threading.Thread(target=self.worker, name="poller", daemon=True).start()
                    self.strip.run()
                    return
                log.warning("字条窗口创建失败，回退托盘图标")
                self.strip = None
            except Exception as e:
                log.exception("字条模式异常，回退托盘图标: %s", e)
                self.strip = None

        for key, st in self.states.items():
            kind = self.kind_of(key)
            icon = pystray.Icon(
                name=f"batt_{key}",
                icon=icons.render(st.value, kind, self.low, dim=st.dim),
                title=self.tooltip(),
                menu=self.make_menu(),
            )
            self.icons[key] = icon

        t = threading.Thread(target=self.worker, name="poller", daemon=True)
        t.start()

        keys = list(self.icons.keys())
        if not keys:
            return
        # 第一个图标跑在后台线程，最后一个占用主线程消息循环
        for k in keys[:-1]:
            self.icons[k].run_detached()
        self.icons[keys[-1]].run()


def main():
    enable_dpi_awareness()
    setup_logging()
    if not single_instance():
        log.info("已有实例在运行，退出")
        return
    enable_dark_menus()
    log.info("启动，Python=%s", sys.executable)
    try:
        App().run()
    except Exception:
        log.exception("主循环异常")
        raise


if __name__ == "__main__":
    main()
