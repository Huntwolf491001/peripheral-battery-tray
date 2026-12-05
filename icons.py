# -*- coding: utf-8 -*-
"""
icons.py —— 托盘图标绘制（方案 G：系统 Fluent 字形 + 电量数字）

设计来源：BatteryHub（krisgfx9/Wireless-Device-Battery-Monitor）
  - 设备字形取自 Windows 自带 Segoe Fluent Icons：鼠标 U+E962 / 键盘 U+E765
  - 单色细线、无底板，跟随系统深/浅色任务栏
  - 低电量数字转红；读数失效（休眠）时整枚图标降透明度
"""
import ctypes
from PIL import Image, ImageDraw, ImageFont

ICON_FONT = r"C:\Windows\Fonts\SegoeIcons.ttf"
F_SEMI = r"C:\Windows\Fonts\seguisb.ttf"
F_BOLD = r"C:\Windows\Fonts\segoeuib.ttf"
F_NARROW = r"C:\Windows\Fonts\ARIALNB.TTF"
F_FALLBACK = r"C:\Windows\Fonts\msyhbd.ttc"

GLYPH = {"mouse": "\uE962", "keyboard": "\uE765"}

DARK_FG = (250, 250, 252)
DARK_RED = (255, 99, 88)
LIGHT_FG = (26, 26, 28)
LIGHT_RED = (196, 32, 28)

_fc = {}
_dark_cache = {"t": 0.0, "v": True}


def tray_px():
    """当前系统托盘图标的目标像素边长"""
    dpi = 96
    try:
        dpi = ctypes.windll.user32.GetDpiForSystem()
    except Exception:
        try:
            hdc = ctypes.windll.user32.GetDC(0)
            dpi = ctypes.windll.gdi32.GetDeviceCaps(hdc, 88)
            ctypes.windll.user32.ReleaseDC(0, hdc)
        except Exception:
            dpi = 96
    return max(16, int(round(16 * dpi / 96.0)))


def system_is_dark():
    """任务栏是否为深色（30 秒缓存）"""
    import time
    now = time.time()
    if now - _dark_cache["t"] < 30:
        return _dark_cache["v"]
    dark = True
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            v, _ = winreg.QueryValueEx(k, "SystemUsesLightTheme")
            dark = (v == 0)
    except Exception:
        dark = True
    _dark_cache.update(t=now, v=dark)
    return dark


def _font(path, size):
    key = (path, size)
    if key not in _fc:
        try:
            _fc[key] = ImageFont.truetype(path, size)
        except Exception:
            try:
                _fc[key] = ImageFont.truetype(F_FALLBACK, size)
            except Exception:
                _fc[key] = ImageFont.load_default()
    return _fc[key]


def _fit(d, text, box_w, box_h):
    """在给定区域选最大字号；三位数优先用窄体"""
    for path in ((F_NARROW, F_SEMI) if len(text) >= 3 else (F_SEMI, F_NARROW)):
        for s in range(box_h + 3, 5, -1):
            f = _font(path, s)
            l, t, r, b = d.textbbox((0, 0), text, font=f)
            if (r - l) <= box_w and (b - t) <= box_h:
                return f
    return _font(F_SEMI, 6)


def _glyph_ink(font, ch):
    """字形真实墨迹范围（去掉字体自带留白）"""
    try:
        return font.getmask(ch).getbbox()
    except Exception:
        return None


def _layout(d, size, text, kind):
    """在 16px 这种极窄格子里分配字形与数字的宽度。

    优先级：数字可读性 > 字形可辨识度。
    返回 (数字字号, 数字宽, 字形字号, 字形墨迹) 或 None。
    """
    ch = GLYPH.get(kind, GLYPH["mouse"])
    gap = 1 if size <= 16 else 2
    # 大图标时给字形留出约 1/3 宽度，避免数字独大、比例失衡
    min_gw = max(6, int(size * 0.36)) if size >= 20 else 6
    best = None
    for df in range(size - 2, 6, -1):
        f = _font(F_SEMI if len(text) < 3 else F_NARROW, df)
        l, t, r, b = d.textbbox((0, 0), text, font=f)
        wd = r - l
        budget = size - wd - gap
        if budget < 6:
            continue
        gpick = None
        for gs in range(size - 2, 4, -1):
            ink = _glyph_ink(_font(ICON_FONT, gs), ch)
            if not ink:
                continue
            gw, gh = ink[2] - ink[0], ink[3] - ink[1]
            if gw <= budget and gw >= min_gw and gh >= 5:
                gpick = (gs, ink)
                break
        if gpick:
            score = df * 100 + gpick[0]
            if best is None or score > best[0]:
                best = (score, df, wd, gpick)
    if not best:
        return None
    _, df, wd, (gs, ink) = best
    return df, wd, gs, ink


def render(value, kind="mouse", low_threshold=20, size=None, dark=None, dim=False, glyph="auto"):
    """生成一枚托盘图标（RGBA）

    glyph:
      "auto"   16px 这种窄格子优先保证数字可读，20px 以上才带设备字形
      "always" 始终带字形（数字会被压小）
      "never"  纯数字
    """
    size = size or tray_px()
    if dark is None:
        dark = system_is_dark()
    fg = DARK_FG if dark else LIGHT_FG
    red = DARK_RED if dark else LIGHT_RED

    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    text = "--" if value is None else str(value)
    low = value is not None and value < low_threshold
    color = red if low else fg

    use_glyph = glyph == "always" or (glyph == "auto" and size >= 24)
    lay = _layout(d, size, text, kind) if (use_glyph and len(text) <= 2) else None

    if lay:
        df, wd, gs, ink = lay
        ch = GLYPH.get(kind, GLYPH["mouse"])
        gf = _font(ICON_FONT, gs)
        gw, gh = ink[2] - ink[0], ink[3] - ink[1]
        d.text((-ink[0], (size - gh) / 2 - ink[1]), ch, font=gf, fill=color)
        x0 = gw + (1 if size <= 16 else 2)
        f = _font(F_SEMI, df)
        d.text(((x0 + size) / 2, size / 2), text, font=f, fill=color, anchor="mm")
    else:
        # 纯数字：用粗体尽量占满格子；三位数用 -1px 负字距挤出空间（借鉴 BatteryHub）
        track = -1 if (size <= 16 and len(text) >= 3) else 0
        f = _fit_bold(d, text, size - 1, size - 1, track)
        _draw_tracked(d, text, f, color, size / 2, size / 2, track)

    if dim:
        a = im.getchannel("A").point(lambda v: int(v * 0.72))
        im.putalpha(a)
    return im



def _track_width(d, text, font, tracking):
    return sum(d.textlength(ch, font=font) for ch in text) + tracking * (len(text) - 1)


def _draw_tracked(d, text, font, color, cx, cy, tracking):
    adv = [d.textlength(ch, font=font) for ch in text]
    total = sum(adv) + tracking * (len(text) - 1)
    x = cx - total / 2
    for ch, a in zip(text, adv):
        d.text((x, cy), ch, font=font, fill=color, anchor="lm")
        x += a + tracking


def _fit_bold(d, text, box_w, box_h, tracking=0):
    """在给定区域内选最大字号（考虑负字距）"""
    for path in ((F_NARROW, F_BOLD) if len(text) >= 3 else (F_BOLD, F_NARROW)):
        for s in range(box_h + 4, 6, -1):
            f = _font(path, s)
            l, t, r, b = d.textbbox((0, 0), text, font=f)
            if _track_width(d, text, f, tracking) <= box_w and (b - t) <= box_h:
                return f
    return _font(F_BOLD, 6)


def preview(path="icon_preview.png"):
    """深/浅任务栏 × 16/24px 自检图"""
    zoom = 8
    cases = [("mouse", 95), ("mouse", 8), ("keyboard", 22), ("keyboard", 100), ("mouse", None)]
    sizes = [16, 24]
    cw = 24 * zoom + 16
    pad = 10
    label_w = 150
    W = label_w + len(sizes) * cw * 2 + pad * 3
    H = pad + len(cases) * (cw + pad)
    sheet = Image.new("RGB", (W, H), (18, 18, 20))
    d = ImageDraw.Draw(sheet)
    f = ImageFont.truetype(r"C://Windows//Fonts//msyh.ttc", 14)
    for ri, (kind, val) in enumerate(cases):
        y = pad + ri * (cw + pad)
        d.text((pad, y + cw // 2 - 8), f"{kind} {val}", font=f, fill=(220, 220, 226))
        ci = 0
        for S in sizes:
            for dark in (True, False):
                img = render(val, kind, size=S, dark=dark)
                bg = Image.new("RGBA", (S, S), ((32, 32, 32) if dark else (243, 243, 243)) + (255,))
                big = Image.alpha_composite(bg, img).resize((S * zoom, S * zoom), Image.NEAREST)
                x = label_w + ci * cw
                sheet.paste(big.convert("RGB"), (x, y))
                ci += 1
    sheet.save(path)
    return path


if __name__ == "__main__":
    print("tray_px =", tray_px(), "dark =", system_is_dark())
    print("预览:", preview())
