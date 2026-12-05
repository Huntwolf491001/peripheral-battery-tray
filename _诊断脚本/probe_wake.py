# -*- coding: utf-8 -*-
"""probe_wake.py —— 测量休眠设备应答的延迟：发指令后死等 3 秒，记录首帧时间"""
import sys, os, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import hid, battery_core as bc

cfg = bc.load_config(); d = cfg["devices"]["mouse"]
path = bc.find_path(d["vendor_id"], d["product_id"], d["path_marker"])
print("path:", bool(path))

for trial in range(6):
    dev = hid.device(); dev.open_path(path)
    try:
        # 排空
        t0 = time.time()
        while time.time() - t0 < 0.15:
            if not dev.read(64, 20):
                break
        t_send = time.time()
        dev.write(bc.build_dareu(4, 8))
        got = None
        while time.time() - t_send < 3.0:
            raw = dev.read(64, 100)
            if not raw:
                continue
            b = bytes(raw)
            if len(b) >= 9 and b[1] == 4:
                got = (time.time() - t_send, b)
                break
        if got:
            dt, b = got
            print(f"  #{trial+1}  应答延迟 {dt*1000:6.0f} ms   level={b[6]:3d}  {b[:10].hex(' ')}")
        else:
            print(f"  #{trial+1}  3 秒内无应答")
    finally:
        dev.close()
    time.sleep(1.0)
