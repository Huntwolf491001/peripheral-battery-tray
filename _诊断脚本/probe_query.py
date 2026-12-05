# -*- coding: utf-8 -*-
"""
probe_query.py —— 达尔优 AE6 V2 电量查询（依据官方网页驱动 jmdevice.js 逆向结果）
协议：
  report ID = 0x08，负载 16 字节
  负载 = [0x04, 0*14, CHECKSUM]
  CHECKSUM = (0x55 - sum(前16字节含reportID)) & 0xFF
  响应 16 字节负载：Data[0]=0x04, Data[5]=电量, Data[6]=状态
"""
import time
import hid

VID, PID, MARKER = 0x260D, 0x1261, "col05"


def checksum(buf17):
    return (0x55 - sum(buf17[:16])) & 0xFF


def build(cmd=0x04):
    b = bytearray(17)
    b[0] = 0x08          # report ID
    b[1] = cmd
    b[16] = checksum(b)
    return bytes(b)


def drain(dev, ms=30):
    n = 0
    while True:
        d = dev.read(64, ms)
        if not d:
            return n
        n += 1


def main():
    path = None
    for d in hid.enumerate(VID, PID):
        if MARKER in d["path"].decode("utf-8", "replace").lower():
            path = d["path"]
            break
    if not path:
        raise SystemExit("未找到 0xFF02 通道")

    dev = hid.device()
    dev.open_path(path)
    print("已打开:", path.decode("utf-8", "replace"))
    print("查询报文:", build().hex(" "))

    for i in range(3):
        drain(dev)
        dev.write(build())
        deadline = time.time() + 1.0
        got = None
        while time.time() < deadline:
            d = dev.read(64, 200)
            if not d:
                continue
            b = bytes(d)
            # 只认命令回显为 0x04 的应答（0x0A 是心跳通知）
            if len(b) >= 17 and b[1] == 0x04:
                got = b
                break
        if got:
            payload = got[1:]
            print(f"[{i+1}] 应答 {got.hex(' ')}")
            print(f"     Data[5] 电量 = {payload[5]}   Data[6] 状态 = {payload[6]}   "
                  f"校验字节 = {payload[15]:#04x}")
        else:
            print(f"[{i+1}] 1 秒内无 0x04 应答")
        time.sleep(0.4)

    dev.close()


if __name__ == "__main__":
    main()
