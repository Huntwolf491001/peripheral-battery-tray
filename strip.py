# -*- coding: utf-8 -*-
"""
strip.py —— 任务栏字条（替代托盘图标）

原理（与 BatteryHub 相同）：
  1. FindWindow("Shell_TrayWnd") 拿任务栏
  2. 建 WS_POPUP + WS_EX_TOPMOST + WS_EX_LAYERED + WS_EX_TOOLWINDOW + WS_EX_NOACTIVATE 窗口
  3. 量 TrayNotifyWnd 左边界，把自己贴在它左边（间隙可配）
  4. UpdateLayeredWindow 贴 32 位预乘 alpha 位图，每秒重定位跟随任务栏

注：实测 Win11 的 XAML 任务栏会盖住 WS_CHILD 子窗口，因此这里用置顶弹窗。
"""
import ctypes
import threading
from ctypes import wintypes as wt

from PIL import Image, ImageDraw, ImageFont

u32 = ctypes.windll.user32
gdi = ctypes.windll.gdi32
k32 = ctypes.windll.kernel32

ICON_FONT = r"C:\Windows\Fonts\SegoeIcons.ttf"
TEXT_FONT = r"C:\Windows\Fonts\segoeuib.ttf"

WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [("cbSize", wt.UINT), ("style", wt.UINT), ("lpfnWndProc", WNDPROC),
                ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON), ("hCursor", wt.HANDLE),
                ("hbrBackground", wt.HBRUSH), ("lpszMenuName", wt.LPCWSTR),
                ("lpszClassName", wt.LPCWSTR), ("hIconSm", wt.HICON)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
                ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte)]


class TRACKMOUSEEVENT(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("dwFlags", wt.DWORD),
                ("hwndTrack", wt.HWND), ("dwHoverTime", wt.DWORD)]


class BMIH(ctypes.Structure):
    _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
                ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
                ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", wt.LONG), ("biYPelsPerMeter", wt.LONG),
                ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD)]


u32.GetWindow.restype = wt.HWND
u32.GetWindow.argtypes = [wt.HWND, wt.UINT]
u32.GetWindowLongW.restype = ctypes.c_long
u32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
u32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int,
                            ctypes.c_int, ctypes.c_int, wt.UINT]
u32.SetWindowPos.restype = wt.BOOL
u32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
u32.ShowWindow.restype = wt.BOOL
u32.WindowFromPoint.restype = wt.HWND
u32.WindowFromPoint.argtypes = [wt.POINT]
u32.IsWindowVisible.argtypes = [wt.HWND]
u32.IsWindowVisible.restype = wt.BOOL
u32.FindWindowExW.restype = wt.HWND
u32.FindWindowExW.argtypes = [wt.HWND, wt.HWND, wt.LPCWSTR, wt.LPCWSTR]
u32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
u32.DefWindowProcW.restype = ctypes.c_ssize_t
u32.FindWindowW.restype = wt.HWND
u32.FindWindowW.argtypes = [wt.LPCWSTR, wt.LPCWSTR]
u32.CreateWindowExW.restype = wt.HWND
u32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD,
                               ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                               wt.HWND, wt.HMENU, wt.HINSTANCE, ctypes.c_void_p]
u32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
u32.GetWindowRect.restype = wt.BOOL
u32.GetDpiForWindow.argtypes = [wt.HWND]
u32.GetDpiForWindow.restype = wt.UINT
u32.CreatePopupMenu.restype = wt.HMENU
u32.CreatePopupMenu.argtypes = []
u32.TrackPopupMenu.argtypes = [wt.HMENU, wt.UINT, ctypes.c_int, ctypes.c_int,
                               ctypes.c_int, wt.HWND, ctypes.c_void_p]
u32.TrackPopupMenu.restype = wt.UINT

# --- 窗口创建/销毁/消息循环：句柄与消息结构必须声明，否则 64 位下会被截断 ---
u32.RegisterClassExW.argtypes = [ctypes.c_void_p]
u32.RegisterClassExW.restype = wt.ATOM
u32.DestroyWindow.argtypes = [wt.HWND]
u32.DestroyWindow.restype = wt.BOOL
u32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
u32.PostMessageW.restype = wt.BOOL
u32.PostQuitMessage.argtypes = [ctypes.c_int]
u32.PostQuitMessage.restype = None
u32.GetMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT]
u32.GetMessageW.restype = wt.BOOL
u32.TranslateMessage.argtypes = [ctypes.POINTER(wt.MSG)]
u32.TranslateMessage.restype = wt.BOOL
u32.DispatchMessageW.argtypes = [ctypes.POINTER(wt.MSG)]
u32.DispatchMessageW.restype = ctypes.c_ssize_t
u32.SetTimer.argtypes = [wt.HWND, ctypes.c_size_t, wt.UINT, ctypes.c_void_p]
u32.SetTimer.restype = ctypes.c_size_t
u32.KillTimer.argtypes = [wt.HWND, ctypes.c_size_t]
u32.KillTimer.restype = wt.BOOL
u32.SetForegroundWindow.argtypes = [wt.HWND]
u32.SetForegroundWindow.restype = wt.BOOL
u32.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]
u32.GetCursorPos.restype = wt.BOOL
u32.TrackMouseEvent.argtypes = [ctypes.c_void_p]
u32.TrackMouseEvent.restype = wt.BOOL
u32.AppendMenuW.argtypes = [wt.HMENU, wt.UINT, ctypes.c_size_t, wt.LPCWSTR]
u32.AppendMenuW.restype = wt.BOOL
u32.DestroyMenu.argtypes = [wt.HMENU]
u32.DestroyMenu.restype = wt.BOOL

# --- WinEvent 钩子：回调句柄是 64 位指针 ---
u32.SetWinEventHook.argtypes = [wt.DWORD, wt.DWORD, wt.HMODULE, ctypes.c_void_p,
                                wt.DWORD, wt.DWORD, wt.DWORD]
u32.SetWinEventHook.restype = wt.HANDLE
u32.UnhookWinEvent.argtypes = [wt.HANDLE]
u32.UnhookWinEvent.restype = wt.BOOL

# --- GDI：HDC / HBITMAP / HGDIOBJ 全是 64 位句柄，不声明必然截断 ---
u32.GetDC.argtypes = [wt.HWND]
u32.GetDC.restype = wt.HDC
u32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
u32.ReleaseDC.restype = ctypes.c_int
gdi.CreateCompatibleDC.argtypes = [wt.HDC]
gdi.CreateCompatibleDC.restype = wt.HDC
gdi.DeleteDC.argtypes = [wt.HDC]
gdi.DeleteDC.restype = wt.BOOL
gdi.CreateDIBSection.argtypes = [wt.HDC, ctypes.c_void_p, wt.UINT,
                                 ctypes.POINTER(ctypes.c_void_p), wt.HANDLE, wt.DWORD]
gdi.CreateDIBSection.restype = wt.HBITMAP
gdi.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
gdi.SelectObject.restype = wt.HGDIOBJ
gdi.DeleteObject.argtypes = [wt.HGDIOBJ]
gdi.DeleteObject.restype = wt.BOOL
u32.UpdateLayeredWindow.argtypes = [wt.HWND, wt.HDC, ctypes.POINTER(wt.POINT),
                                    ctypes.POINTER(wt.SIZE), wt.HDC,
                                    ctypes.POINTER(wt.POINT), wt.DWORD,
                                    ctypes.c_void_p, wt.DWORD]
u32.UpdateLayeredWindow.restype = wt.BOOL

k32.GetModuleHandleW.argtypes = [wt.LPCWSTR]
k32.GetModuleHandleW.restype = wt.HMODULE


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT),
                ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]


u32.GetForegroundWindow.restype = wt.HWND
u32.GetForegroundWindow.argtypes = []
u32.GetAncestor.restype = wt.HWND
u32.GetAncestor.argtypes = [wt.HWND, wt.UINT]
u32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
u32.GetClassNameW.restype = ctypes.c_int
u32.MonitorFromWindow.restype = wt.HANDLE
u32.MonitorFromWindow.argtypes = [wt.HWND, wt.DWORD]
u32.GetMonitorInfoW.argtypes = [wt.HANDLE, ctypes.POINTER(MONITORINFO)]
u32.GetMonitorInfoW.restype = wt.BOOL
dw = ctypes.windll.dwmapi
dw.DwmGetWindowAttribute.argtypes = [wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD]
dw.DwmGetWindowAttribute.restype = ctypes.c_long

WS_EX_LAYERED = 0x00080000
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
WS_POPUP = 0x80000000
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_NOOWNERZORDER = 0x0200
SWP_SHOWWINDOW = 0x0040
HWND_TOP = 0
MONITOR_DEFAULTTOPRIMARY = 0x00000001
DWMWA_EXTENDED_FRAME_BOUNDS = 9
SW_HIDE = 0

WM_DESTROY = 0x0002
WM_TIMER = 0x0113
WM_MOUSEMOVE = 0x0200
WM_MOUSELEAVE = 0x02A3
TME_LEAVE = 0x00000002
EVENT_SYSTEM_FOREGROUND = 0x0003
WINEVENT_OUTOFCONTEXT = 0x0000
WM_APP_RAISE = 0x8001
WM_APP_REPAINT = 0x8002
WinEventProc = ctypes.WINFUNCTYPE(None, wt.HANDLE, wt.DWORD, wt.HWND, wt.LONG, wt.LONG, wt.DWORD, wt.DWORD)
WM_LBUTTONUP = 0x0202
WM_RBUTTONUP = 0x0205
WM_NULL = 0x0000
WM_DPICHANGED = 0x02E0

CMD_REFRESH, CMD_AUTOSTART, CMD_EXIT = 1, 2, 3
CMD_ALIGN_TRAY, CMD_ALIGN_CENTER, CMD_ALIGN_LEFT = 11, 12, 13


SS = 4  # 手绘图标的超采样倍数


def _hand_mouse(px, stroke, color):
    n = px * SS
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w, h = int(n * 0.58), int(n * 0.92)
    x, y = (n - w) // 2, (n - h) // 2
    r = int(w * 0.48)
    sw = max(1, int(stroke * SS))
    d.rounded_rectangle([x, y, x + w - 1, y + h - 1], radius=r, outline=color + (255,), width=sw)
    d.line([n // 2, y + sw // 2, n // 2, y + int(h * 0.30)], fill=color + (255,), width=sw)
    return im.resize((px, px), Image.LANCZOS)


def _hand_keyboard(px, stroke, color):
    n = px * SS
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w, h = int(n * 0.95), int(n * 0.60)
    x, y = (n - w) // 2, (n - h) // 2
    r = int(n * 0.10)
    sw = max(1, int(stroke * SS))
    d.rounded_rectangle([x, y, x + w - 1, y + h - 1], radius=r, outline=color + (255,), width=sw)
    dot = max(2, int(n * 0.085))
    gap = int(n * 0.05)
    cols, rows = 4, 2
    total = cols * dot + (cols - 1) * gap
    sx = x + (w - total) // 2
    sy = y + int(h * 0.28)
    for r_i in range(rows):
        for c_i in range(cols):
            dx = sx + c_i * (dot + gap)
            dy = sy + r_i * (dot + int(gap * 0.8))
            d.rectangle([dx, dy, dx + dot - 1, dy + dot - 1], fill=color + (255,))
    return im.resize((px, px), Image.LANCZOS)


def _hand_headset(px, stroke, color):
    """头戴式耳机：上方一道头梁弧 + 左右两个耳罩"""
    n = px * SS
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w, h = int(n * 0.80), int(n * 0.84)
    x, y = (n - w) // 2, (n - h) // 2
    sw = max(1, int(stroke * SS))
    cup_w = max(3, int(n * 0.20))
    cup_h = int(h * 0.50)
    # 头梁：只画上半圈，两端正好落在耳罩顶部
    d.arc([x, y, x + w - 1, y + int(h * 0.90)], 180, 360,
          fill=color + (255,), width=sw)
    cy = y + int(h * 0.42)
    rad = max(1, int(cup_w * 0.45))
    d.rounded_rectangle([x, cy, x + cup_w - 1, cy + cup_h - 1], radius=rad,
                        outline=color + (255,), width=sw)
    d.rounded_rectangle([x + w - cup_w, cy, x + w - 1, cy + cup_h - 1], radius=rad,
                        outline=color + (255,), width=sw)
    return im.resize((px, px), Image.LANCZOS)


_GLYPH_DRAW = {"mouse": _hand_mouse, "keyboard": _hand_keyboard, "headset": _hand_headset}


def _glyph(kind, px, color):
    stroke = max(1.5, 1.8 * (px / 21.0))
    return _GLYPH_DRAW.get(kind, _hand_mouse)(px, stroke, color)



class Strip:
    """任务栏字条：一条横向的「设备字形 + 电量」"""

    def __init__(self, on_refresh=None, on_toggle_startup=None, on_exit=None,
                 is_startup=False, gap=6, align="tray", height=32, on_set_align=None,
                 hide_on_fullscreen=True):
        self.on_refresh = on_refresh or (lambda *a: None)
        self.on_toggle_startup = on_toggle_startup or (lambda *a: None)
        self.on_exit = on_exit or (lambda *a: None)
        self.on_set_align = on_set_align or (lambda *a: None)
        self.is_startup = is_startup
        self.gap = gap
        self.align = align
        self.base_h = height

        self.items = []          # [(kind, value, low, stale)]
        self.hwnd = None
        self.hdc_screen = None
        self.mem_dc = None
        self.bitmap = None
        self.size = (10, 10)
        self.item_rects = []
        self.hover = -1
        self._tracking = False
        self._last_geom = None
        self._shown = False
        self._hook = None
        self._tick = 0
        self._evt_proc = WinEventProc(self._on_foreground)
        self._scale = 1.0
        self._proc = WNDPROC(self._wndproc)
        self.hide_on_fullscreen = bool(hide_on_fullscreen)
        self._fullscreen_hidden = False
        self._repaint_pending = False   # 是否已有待处理的 WM_APP_REPAINT
        # 窗口在主线程创建并跑消息循环，但 update()/repaint() 会被轮询线程调用。
        # 这把锁保护跨线程共享的状态（items / hover / item_rects / _last_geom /
        # _scale / _fullscreen_hidden），并让"渲染+贴图"成为原子操作。
        # 用 RLock：_blit 内部会调 _raise_top，refresh_geometry 会调 repaint，
        # 同一线程重入不能死锁。
        self._lock = threading.RLock()

    # ------------------------------------------------------------ 主题
    @staticmethod
    def _palette():
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
                light = winreg.QueryValueEx(k, "SystemUsesLightTheme")[0] == 1
        except Exception:
            light = False
        if light:
            return dict(fg=(26, 26, 28), red=(186, 66, 62), mouse=(26, 26, 28),
                        kbd=(26, 26, 28), hover=(0, 0, 0, 22), charge=(0, 120, 212))
        return dict(fg=(250, 250, 252), red=(255, 138, 130), mouse=(250, 250, 252),
                    kbd=(250, 250, 252), hover=(255, 255, 255, 26), charge=(96, 205, 255))

    # ------------------------------------------------------------ 渲染
    def _render(self):
        s = self._scale
        h = int(round(self.base_h * s))
        f_text = ImageFont.truetype(TEXT_FONT, int(round(14 * s)))
        f_bolt = ImageFont.truetype(ICON_FONT, int(round(15 * s)))
        p = self._palette()
        gap_item = int(round(10 * s))
        pad = int(round(7 * s))
        mouse_px = int(round(21 * s))
        kbd_px = int(round(24 * s))
        glyph_px = {"mouse": mouse_px, "keyboard": kbd_px, "headset": int(round(23 * s))}
        tmp = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
        bolt_ch = "\uE945"
        bolt_w = tmp.textbbox((0, 0), bolt_ch, font=f_bolt)[2] + int(round(2 * s))

        glyphs, texts, bolts = [], [], []
        for kind, val, low, stale, charging in self.items:
            alpha = 200 if stale else 255
            col = p["red"] if low else p["fg"]
            col = tuple(int(c * alpha / 255) for c in col)
            glyphs.append(_glyph(kind, glyph_px.get(kind, mouse_px), col))
            texts.append(f"{val}%")
            # 读数失效时不显示充电标志，避免"睡着还在充电"的误导
            bolts.append(bool(charging) and not stale)

        widths = []
        for g, t, b in zip(glyphs, texts, bolts):
            w = g.width + int(round(4 * s)) + tmp.textbbox((0, 0), t, font=f_text)[2]
            if b:
                w += bolt_w
            widths.append(w)

        w = pad * 2 + sum(widths) + gap_item * max(0, len(widths) - 1)
        im = Image.new("RGBA", (w, h), (0, 0, 0, 1))
        d = ImageDraw.Draw(im)

        rects = []
        x = pad
        hover_pad = int(7 * s)
        for gw in widths:
            rects.append((x - hover_pad, x + gw + hover_pad))
            x += gw + gap_item
        self.item_rects = [(int(a), int(b)) for a, b in rects]

        if 0 <= self.hover < len(rects):
            a, b = rects[self.hover]
            d.rounded_rectangle([a, 0, b, h - 1], radius=int(5 * s), fill=p["hover"])

        x = pad
        for g, t, b, (kind, val, low, stale, charging) in zip(glyphs, texts, bolts, self.items):
            alpha = 200 if stale else 255
            col = p["red"] if low else p["fg"]
            im.alpha_composite(g, (x, int((h - g.height) / 2)))
            x += g.width + int(round(4 * s))
            d.text((x, h / 2), t, font=f_text, fill=col + (alpha,), anchor="lm")
            x += tmp.textbbox((0, 0), t, font=f_text)[2]
            if b:
                d.text((x + int(round(2 * s)), h / 2), bolt_ch, font=f_bolt,
                       fill=p["charge"] + (alpha,), anchor="lm")
                x += bolt_w
            x += gap_item
        return im

    # ------------------------------------------------------------ 贴图
    def _blit(self, im):
        w, h = im.size
        self.size = (w, h)
        bgra = im.tobytes("raw", "BGRA")
        # UpdateLayeredWindow 要求 alpha 预乘，否则半透明区域发白
        import numpy as np
        arr = np.frombuffer(bgra, dtype=np.uint8).reshape(h, w, 4).astype(np.float32)
        arr[:, :, 0] *= arr[:, :, 3] / 255.0
        arr[:, :, 1] *= arr[:, :, 3] / 255.0
        arr[:, :, 2] *= arr[:, :, 3] / 255.0
        prem = arr.astype(np.uint8).tobytes()

        bmi = BMIH()
        bmi.biSize = ctypes.sizeof(bmi)
        bmi.biWidth = w
        bmi.biHeight = -h
        bmi.biPlanes = 1
        bmi.biBitCount = 32
        ppv = ctypes.c_void_p()
        hbmp = gdi.CreateDIBSection(self.mem_dc, ctypes.byref(bmi), 0, ctypes.byref(ppv), None, 0)
        ctypes.memmove(ppv, prem, len(prem))
        old = gdi.SelectObject(self.mem_dc, hbmp)

        sz = wt.SIZE(w, h)
        src = wt.POINT(0, 0)
        bf = BLENDFUNCTION(0, 0, 255, 1)
        x, y = self._position(w, h)
        u32.UpdateLayeredWindow(self.hwnd, self.hdc_screen, ctypes.byref(wt.POINT(x, y)),
                                ctypes.byref(sz), self.mem_dc, ctypes.byref(src), 0,
                                ctypes.byref(bf), 2)
        gdi.SelectObject(self.mem_dc, old)
        gdi.DeleteObject(hbmp)
        geom = (x, y, w, h)
        if geom != self._last_geom or not self._shown:
            u32.SetWindowPos(self.hwnd, 0, x, y, w, h,
                             SWP_NOACTIVATE | SWP_NOZORDER | SWP_SHOWWINDOW)
            self._last_geom = geom
            self._shown = True
        self._raise_top()

    # ------------------------------------------------------------ 定位
    def _position(self, w, h):
        bar = u32.FindWindowW("Shell_TrayWnd", None)
        br = wt.RECT()
        u32.GetWindowRect(bar, ctypes.byref(br))
        tray = u32.FindWindowExW(bar, None, "TrayNotifyWnd", None)
        tr = wt.RECT()
        if tray and u32.GetWindowRect(tray, ctypes.byref(tr)) and tr.left > br.left:
            right_limit = tr.left - int(round(self.gap * self._scale))
        else:
            right_limit = br.right - int(round(180 * self._scale))

        if self.align == "center":
            x = br.left + (br.right - br.left - w) // 2
        elif self.align == "left":
            x = br.left + int(round(8 * self._scale))
        else:  # "tray"
            x = right_limit - w
        y = br.top + (br.bottom - br.top - h) // 2
        return int(x), int(y)

    def _update_scale(self):
        bar = u32.FindWindowW("Shell_TrayWnd", None)
        dpi = u32.GetDpiForWindow(bar) or 96
        new = dpi / 96.0
        if abs(new - self._scale) > 0.01:
            self._scale = new
            return True
        return False

    # ------------------------------------------------------------ 窗口
    def _wndproc(self, hwnd, msg, wp, lp):
        if msg == WM_TIMER:
            self._sync_fullscreen()
            if self._fullscreen_hidden:
                return 0
            self._tick += 1
            self._ensure_top()
            if self._tick % 10 == 0:
                self.refresh_geometry()
            return 0
        if msg == WM_APP_RAISE:
            with self._lock:
                if not self._fullscreen_hidden and self.hwnd:
                    self._raise_top()
            return 0
        if msg == WM_APP_REPAINT:
            # 轮询线程发来的重绘请求：贴图必须在窗口所属的主线程做
            with self._lock:
                self._repaint_pending = False
            self.repaint()
            return 0
        if msg == WM_MOUSEMOVE:
            self._on_mouse_move(lp)
            return 0
        if msg == WM_MOUSELEAVE:
            with self._lock:
                self._tracking = False
                if self.hover != -1:
                    self.hover = -1
                    self.repaint()
            return 0
        if msg == WM_LBUTTONUP:
            self.on_refresh()
            return 0
        if msg == WM_RBUTTONUP:
            self._menu()
            return 0
        if msg == WM_DPICHANGED:
            with self._lock:
                self._update_scale()
                self.repaint()
            return 0
        if msg == WM_DESTROY:
            u32.PostQuitMessage(0)
            return 0
        return u32.DefWindowProcW(hwnd, msg, wp, lp)

    def _on_foreground(self, hook, event, hwnd, idobj, idchild, thread, ms):
        """任务栏被点到前台时，立即把自己的窗口提回最上层（毫秒级，看不出闪）"""
        try:
            if not hwnd:
                return
            root = u32.GetAncestor(hwnd, 2)  # GA_ROOT
            bar = u32.FindWindowW("Shell_TrayWnd", None)
            if root == bar:
                u32.PostMessageW(self.hwnd, WM_APP_RAISE, 0, 0)
        except Exception:
            pass

    def _taskbar_above(self):
        """任务栏是否压在我们上面（沿 z 序往上找）"""
        bar = u32.FindWindowW("Shell_TrayWnd", None)
        w = u32.GetWindow(self.hwnd, 3)  # GW_HWNDPREV
        n = 0
        while w and n < 64:
            if w == bar:
                return True
            w = u32.GetWindow(w, 3)
            n += 1
        return False

    def _ensure_top(self):
        """被任务栏盖住、被隐藏或被其他窗口遮挡时，把自己插回任务栏正上方"""
        with self._lock:
            if self._fullscreen_hidden or not self.hwnd:
                return
            try:
                if not u32.IsWindowVisible(self.hwnd):
                    u32.ShowWindow(self.hwnd, 8)   # SW_SHOWNA
                    self._raise_top()
                    return
                covered = self._taskbar_above()
                if not covered:
                    w, h = self.size
                    if self._last_geom:
                        x, y = self._last_geom[0], self._last_geom[1]
                    else:
                        x, y = self._position(w, h)
                    pt = wt.POINT(x + w // 2, y + h // 2)
                    covered = u32.WindowFromPoint(pt) != self.hwnd
                if covered:
                    self._raise_top()
            except Exception:
                pass

    def _raise_top(self):
        """插到任务栏正上方：above = 任务栏上面那个窗口（与 BatteryHub 同法）"""
        bar = u32.FindWindowW("Shell_TrayWnd", None)
        if not bar:
            return
        above = u32.GetWindow(bar, 3)      # GW_HWNDPREV
        top = bool(u32.GetWindowLongW(bar, -20) & 0x00000008)  # GWL_EXSTYLE & WS_EX_TOPMOST
        if not above:
            above = -1 if top else 0       # HWND_TOPMOST : HWND_TOP
        u32.SetWindowPos(self.hwnd, above, 0, 0, 0, 0,
                         SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE | SWP_NOOWNERZORDER)

    # ------------------------------------------------------------ 全屏避让
    def _is_fullscreen(self):
        """前台窗口是否铺满任务栏所在屏幕（全屏独占 / 无边框全屏游戏）"""
        try:
            fg = u32.GetForegroundWindow()
            if not fg or fg == self.hwnd:
                return False
            buf = ctypes.create_unicode_buffer(64)
            u32.GetClassNameW(fg, buf, 64)
            if buf.value in ("Shell_TrayWnd", "Progman", "WorkerW", "CabinetWClass"):
                return False

            bar = u32.FindWindowW("Shell_TrayWnd", None)
            mon = u32.MonitorFromWindow(bar or fg, MONITOR_DEFAULTTOPRIMARY)
            mi = MONITORINFO()
            mi.cbSize = ctypes.sizeof(mi)
            if not u32.GetMonitorInfoW(mon, ctypes.byref(mi)):
                return False

            # DWM 的扩展边框才是真正看得见的矩形，比 GetWindowRect 少了隐藏边框
            r = wt.RECT()
            hr = dw.DwmGetWindowAttribute(fg, DWMWA_EXTENDED_FRAME_BOUNDS,
                                          ctypes.byref(r), ctypes.sizeof(r))
            if hr != 0:
                u32.GetWindowRect(fg, ctypes.byref(r))
            m = mi.rcMonitor
            tol = 4   # 容忍 DWM 圆角/边框带来的几像素误差
            return (r.left <= m.left + tol and r.top <= m.top + tol and
                    r.right >= m.right - tol and r.bottom >= m.bottom - tol)
        except Exception:
            return False

    def _sync_fullscreen(self):
        """全屏时藏起字条；退出全屏后恢复显示"""
        if not self.hide_on_fullscreen:
            return
        with self._lock:
            hidden = self._is_fullscreen()
            if hidden == self._fullscreen_hidden:
                return
            self._fullscreen_hidden = hidden
            try:
                if hidden:
                    u32.ShowWindow(self.hwnd, SW_HIDE)
                else:
                    self._last_geom = None
                    self.repaint()
                    u32.ShowWindow(self.hwnd, 8)   # SW_SHOWNA
                    self._raise_top()
            except Exception:
                pass

    def _on_mouse_move(self, lp):
        with self._lock:
            if not self._tracking:
                tme = TRACKMOUSEEVENT(ctypes.sizeof(TRACKMOUSEEVENT), TME_LEAVE, self.hwnd, 0)
                u32.TrackMouseEvent(ctypes.byref(tme))
                self._tracking = True
            x = ctypes.c_short(lp & 0xFFFF).value
            idx = -1
            for i, (a, b) in enumerate(self.item_rects):
                if a <= x <= b:
                    idx = i
                    break
            if idx != self.hover:
                self.hover = idx
                self.repaint()

    def _menu(self):
        hm = u32.CreatePopupMenu()
        u32.AppendMenuW(hm, 0x0000, CMD_REFRESH, "立即刷新电量")
        u32.AppendMenuW(hm, 0x0000, 0, None)
        u32.AppendMenuW(hm, 0x0008 if self.is_startup() else 0x0000, CMD_AUTOSTART, "开机自启动")

        sub = u32.CreatePopupMenu()
        for cid, key, label in ((CMD_ALIGN_TRAY, "tray", "贴通知区域"),
                                (CMD_ALIGN_CENTER, "center", "任务栏居中"),
                                (CMD_ALIGN_LEFT, "left", "靠左")):
            u32.AppendMenuW(sub, 0x0008 if self.align == key else 0x0000, cid, label)
        u32.AppendMenuW(hm, 0x0010, sub, "位置")

        u32.AppendMenuW(hm, 0x0000, 0, None)
        u32.AppendMenuW(hm, 0x0000, CMD_EXIT, "退出")
        pt = wt.POINT()
        u32.GetCursorPos(ctypes.byref(pt))
        u32.SetForegroundWindow(self.hwnd)
        cmd = u32.TrackPopupMenu(hm, 0x0100 | 0x0002, pt.x, pt.y, 0, self.hwnd, None)
        u32.PostMessageW(self.hwnd, WM_NULL, 0, 0)
        u32.DestroyMenu(hm)
        if cmd == CMD_REFRESH:
            self.on_refresh()
        elif cmd == CMD_AUTOSTART:
            self.on_toggle_startup()
        elif cmd == CMD_EXIT:
            self.on_exit()
        elif cmd in (CMD_ALIGN_TRAY, CMD_ALIGN_CENTER, CMD_ALIGN_LEFT):
            with self._lock:
                self.align = {CMD_ALIGN_TRAY: "tray", CMD_ALIGN_CENTER: "center",
                              CMD_ALIGN_LEFT: "left"}[cmd]
                self.on_set_align(self.align)
                self.refresh_geometry()

    def create(self):
        """创建窗口。幂等：已创建过就直接返回，避免重复创建泄漏窗口/DC/钩子"""
        if self.hwnd:
            return True
        hinst = k32.GetModuleHandleW(None)
        cls = "PyBatteryTaskbarStrip"
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(wc)
        wc.lpfnWndProc = self._proc
        wc.hInstance = hinst
        wc.lpszClassName = cls
        u32.RegisterClassExW(ctypes.byref(wc))
        self._update_scale()
        w, h = 10, int(round(self.base_h * self._scale))
        self.hwnd = u32.CreateWindowExW(
            WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
            cls, "", WS_POPUP, 0, 0, w, h, None, None, hinst, None)
        self.hdc_screen = u32.GetDC(None)
        self.mem_dc = gdi.CreateCompatibleDC(self.hdc_screen)
        try:
            self._hook = u32.SetWinEventHook(EVENT_SYSTEM_FOREGROUND, EVENT_SYSTEM_FOREGROUND,
                                             None, self._evt_proc, 0, 0, WINEVENT_OUTOFCONTEXT)
        except Exception:
            self._hook = None
        self._tick = 0
        u32.SetTimer(self.hwnd, 1, 100, None)
        return bool(self.hwnd)

    def refresh_geometry(self):
        """跟随任务栏（位置/尺寸/DPI）"""
        with self._lock:
            if self._fullscreen_hidden or not self.hwnd:
                return
            try:
                w, h = self.size
                x, y = self._position(w, h)
                geom = (x, y, w, h)
                if geom != self._last_geom or not self._shown:
                    u32.SetWindowPos(self.hwnd, 0, x, y, w, h,
                                     SWP_NOACTIVATE | SWP_NOZORDER | SWP_SHOWWINDOW)
                    self._last_geom = geom
                    self._shown = True
            except Exception:
                pass
            # DPI 变了要重绘（字形/字号都会变），重绘后再跟一次位置
            if self._update_scale():
                self.repaint()
            self._raise_top()

    def repaint(self):
        # 渲染与贴图必须原子完成：_render 会写 item_rects，_blit 会写 size/_last_geom，
        # 中途若被主线程的 WM_TIMER 插入，会读到半更新的状态。
        with self._lock:
            if not self.items or self._fullscreen_hidden:
                return
            self._blit(self._render())

    def update(self, items):
        """items: [(kind, value, low, stale, charging)]

        由轮询线程调用。窗口属于主线程（create() 与消息循环都在主线程），
        跨线程直接调 UpdateLayeredWindow / SetWindowPos 并不安全，所以这里只
        写入数据并发一条消息，真正的渲染贴图交给主线程的 WM_APP_REPAINT 处理。

        用 _repaint_pending 合并重复请求：已经有待处理的重绘时不再多发消息，
        否则高频更新会在消息队列里堆积（每次重绘要跑 numpy 预乘，不便宜）。
        """
        with self._lock:
            self.items = list(items)
            if not self.hwnd or self._repaint_pending:
                return
            self._repaint_pending = True
        u32.PostMessageW(self.hwnd, WM_APP_REPAINT, 0, 0)

    def run(self):
        if not self.create():
            raise RuntimeError("字条窗口创建失败")
        msg = wt.MSG()
        while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            u32.TranslateMessage(ctypes.byref(msg))
            u32.DispatchMessageW(ctypes.byref(msg))

    def stop(self):
        """销毁窗口并释放全部 GDI/钩子资源，之后可以再次 create()"""
        with self._lock:
            if self._hook:
                try:
                    u32.UnhookWinEvent(self._hook)
                except Exception:
                    pass
                self._hook = None
            if self.hwnd:
                try:
                    u32.KillTimer(self.hwnd, 1)
                except Exception:
                    pass
                u32.DestroyWindow(self.hwnd)
                self.hwnd = None
            if self.mem_dc:
                try:
                    gdi.DeleteDC(self.mem_dc)
                except Exception:
                    pass
                self.mem_dc = None
            if self.hdc_screen:
                try:
                    u32.ReleaseDC(None, self.hdc_screen)
                except Exception:
                    pass
                self.hdc_screen = None
            self._last_geom = None
            self._shown = False
            self._repaint_pending = False
