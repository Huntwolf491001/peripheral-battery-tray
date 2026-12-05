# -*- coding: utf-8 -*-
"""
probe_langtu.py —— 狼途 T98 接收器电量查询（AA 55 CC 33 帧协议验证）
参照同芯片方案（VID:PID 1A2C:8FFF）公开逆向文档：
  帧 64 字节：AA 55 CC 33 | CMD | payload...
  CMD 0x0E = 电量，应答 [percent, conn]
由于 HID 描述符未使用 report ID，Windows 侧缓冲区首字节需补 0x00。
"""
import time
import hid

VID, PID, MARKER = 0x1A2C, 0x8FFF, "mi_00"
MAGIC = bytes([0xAA, 0x55, 0xCC, 0x33])


def frame(cmd, payload=b""):
    f = bytearray(64)
    f[0:4] = MAGIC
    f[4] = cmd
    f[5:5 + len(payload)] = payload
    return bytes(f)


def find():
    for d in hid.enumerate(VID, PID):
        if MARKER in d["path"].decode("utf-8", "replace").lower():
            return d["path"]
    return None


def listen(dev, secs, rdlen):
    t0 = time.time()
    out = []
    while time.time() - t0 < secs:
        d = dev.read(rdlen, 250)
        if d:
            out.append(bytes(d))
    return out


def show(tag, pkts):
    print(f"  [{tag}] {len(pkts)} 包")
    seen = set()
    for b in pkts:
        h = b.hex(" ")
        if h in seen:
            continue
        seen.add(h)
        print(f"      {h}")


def main():
    path = find()
    if not path:
        raise SystemExit("未找到 MI_00")
    print("通道:", path.decode("utf-8", "replace"))

    dev = hid.device()
    dev.open_path(path)
    print("发送:", frame(0x0E).hex(" "))

    for variant, buf in (
        ("带前导0x00(65B)", b"\x00" + frame(0x0E)),
        ("裸帧(64B)", frame(0x0E)),
    ):
        for _ in range(3):
            try:
                n = dev.write(buf)
                print(f"  写入 {variant}: 返回 {n}")
            except Exception as e:
                print(f"  写入 {variant} 异常: {e}")
            time.sleep(0.05)
        show(variant + " 应答", listen(dev, 2.0, 65))

    print("\n改为纯监听 8 秒（若固件主动推送）：")
    show("被动", listen(dev, 8.0, 65))
    dev.close()


if __name__ == "__main__":
    main()
