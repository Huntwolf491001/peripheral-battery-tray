# -*- coding: utf-8 -*-
"""
probe_kbd.py —— 狼途 T98 接收器：被动监听 + 报表 ID 探测
阶段 1：在 MI_00 的 0xFF02 通道（65 字节）纯监听，抓设备主动上报
阶段 2：若 --write 指定，则逐个探测 report ID（0x00~0x0F）是否存在
"""
import sys
import time
import hid

VID, PID = 0x1A2C, 0x8FFF


def find(marker):
    for d in hid.enumerate(VID, PID):
        if marker in d["path"].decode("utf-8", "replace").lower():
            return d["path"]
    return None


def listen(path, secs, rdlen, label):
    dev = hid.device()
    try:
        dev.open_path(path)
    except Exception as e:
        print(f"[{label}] 打开失败: {e}")
        return
    print(f"[{label}] 监听 {secs}s ...")
    t0 = time.time()
    got = []
    err = 0
    while time.time() - t0 < secs:
        try:
            d = dev.read(rdlen, 300)
        except OSError:
            err += 1
            time.sleep(0.2)
            continue
        if d:
            got.append(bytes(d))
    dev.close()
    print(f"[{label}] 收到 {len(got)} 包，读错误 {err} 次")
    seen = set()
    for b in got:
        h = b.hex(" ")
        if h in seen:
            continue
        seen.add(h)
        print(f"    len={len(b):<3} {h}")
    print()


def probe_report_ids(path):
    dev = hid.device()
    dev.open_path(path)
    print("[探测] report ID 可用性（发 65 字节全零负载）")
    for rid in range(0x00, 0x10):
        buf = bytes([rid]) + bytes(64)
        try:
            n = dev.write(buf)
            if n and n > 0:
                print(f"    RID=0x{rid:02X} 写入成功 ({n} 字节)")
        except Exception as e:
            print(f"    RID=0x{rid:02X} write 异常: {e}")
        time.sleep(0.12)
    dev.close()


def main():
    secs = float(sys.argv[1]) if len(sys.argv) > 1 else 20.0
    p_vendor = find("mi_00")
    p_kbd_a = find("mi_03&col01")
    p_kbd_b = find("mi_03&col04")
    p_ff01 = find("mi_03&col05")

    if p_vendor:
        listen(p_vendor, secs, 65, "MI_00/0xFF02")
    if "--kbd" in sys.argv:
        if p_kbd_a:
            listen(p_kbd_a, secs, 64, "KBD64-A")
        if p_kbd_b:
            listen(p_kbd_b, secs, 64, "KBD64-B")
        if p_ff01:
            listen(p_ff01, secs, 16, "0xFF01")
    if "--write" in sys.argv and p_vendor:
        probe_report_ids(p_vendor)


if __name__ == "__main__":
    main()
