# -*- coding: utf-8 -*-
"""
capture_dareu.py —— 长时间抓取达尔优接收器 0xFF02 通道，记录每个报文的到达时间
用途：观察哪些字节随时间/操作变化，辅助定位电量字段。
运行： python capture_dareu.py [秒数] [输出文件]
"""
import sys
import time
import hid

VID, PID, MARKER = 0x260D, 0x1261, "col05"


def main():
    secs = float(sys.argv[1]) if len(sys.argv) > 1 else 60.0
    out = sys.argv[2] if len(sys.argv) > 2 else "capture_dareu.log"

    path = None
    for d in hid.enumerate(VID, PID):
        if MARKER in d["path"].decode("utf-8", "replace").lower():
            path = d["path"]
            break
    if not path:
        sys.exit("未找到 0xFF02 通道")

    dev = hid.device()
    dev.open_path(path)
    t0 = time.time()
    n = 0
    with open(out, "w", encoding="utf-8") as f:
        while time.time() - t0 < secs:
            d = dev.read(64, 300)
            if d:
                n += 1
                line = f"{time.time() - t0:7.2f}s  {bytes(d).hex(' ')}"
                f.write(line + "\n")
                f.flush()
    dev.close()
    print(f"抓取完成：{n} 个报文 -> {out}")


if __name__ == "__main__":
    main()
