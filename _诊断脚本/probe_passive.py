# -*- coding: utf-8 -*-
"""
probe_passive.py —— 阶段一：被动监听（零写入）
对两款接收器的厂商集合与可疑的 64 字节键盘集合做纯读取，抓取设备主动上报的报文。
不做任何 write / set_feature，因此不存在改配置的风险。

运行： python probe_passive.py [监听秒数]
"""
import sys
import time
import hid

# (标签, VID, PID, 工厂函数: 判断是否为目标集合, 读长度)
TARGETS = [
    ("DAREU/0xFF02", 0x260D, 0x1261, "col05", 64),
    ("DAREU/0xFF06", 0x260D, 0x1261, "col07", 64),
    ("DAREU/0xFF05", 0x260D, 0x1261, "col01", 16),
    ("DAREU/0xFF03", 0x260D, 0x1261, "col02", 16),
    ("LANGTU/KBD64-A", 0x1A2C, 0x8FFF, "mi_03&col01", 64),
    ("LANGTU/KBD64-B", 0x1A2C, 0x8FFF, "mi_03&col04", 64),
    ("LANGTU/0xFF01", 0x1A2C, 0x8FFF, "mi_03&col05", 16),
    ("LANGTU/MI00", 0x1A2C, 0x8FFF, "mi_00", 64),
]


def find_path(vid, pid, marker):
    """返回原始 bytes 路径（hidapi 的 open_path 只接受 bytes）"""
    for d in hid.enumerate(vid, pid):
        p = d["path"]
        if marker in p.decode("utf-8", "replace").lower():
            return p
    return None


def main():
    secs = float(sys.argv[1]) if len(sys.argv) > 1 else 6.0
    print(f"被动监听 {secs:.1f}s/通道，全程不发送任何报文\n")

    for label, vid, pid, marker, rdlen in TARGETS:
        path = find_path(vid, pid, marker)
        if not path:
            print(f"[{label}] 未找到路径，跳过")
            continue

        dev = hid.device()
        try:
            dev.open_path(path)
        except Exception as e:
            print(f"[{label}] 打开失败: {e}")
            continue

        got = []
        t0 = time.time()
        try:
            while time.time() - t0 < secs:
                d = dev.read(rdlen, 250)
                if d:
                    got.append(bytes(d))
        finally:
            dev.close()

        print(f"[{label}] {len(got)} 个报文")
        seen = set()
        for b in got:
            h = b.hex(" ")
            if h in seen:
                continue
            seen.add(h)
            print(f"    len={len(b):<3} {h}")
        print()


if __name__ == "__main__":
    main()
