# -*- coding: utf-8 -*-
"""probe_charge_bounce.py —— 充电状态下连续采样，观察电量字节是否真的在变"""
import sys, os, time, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import hid
import battery_core as bc

cfg = bc.load_config()
d = cfg["devices"]["mouse"]
path = bc.find_path(d["vendor_id"], d["product_id"], d["path_marker"])
print("path ok:", bool(path))

dev = hid.device()
dev.open_path(path)
try:
    dev.write(bc.build_dareu(d.get("command", 0x04), d.get("report_id", 0x08)))
    time.sleep(0.05)
    rows = []
    for i in range(24):
        bc.drain(dev, 64)
        dev.write(bc.build_dareu(d.get("command", 0x04), d.get("report_id", 0x08)))
        deadline = time.time() + 0.4
        got = None
        while time.time() < deadline:
            raw = dev.read(64, 100)
            if not raw:
                continue
            b = bytes(raw)
            if len(b) < 9 or b[1] != d.get("command", 0x04):
                continue
            got = b
            break
        if got is None:
            rows.append((i, None))
            print(f"{i:2d}  <无应答>")
        else:
            lvl, status = got[6], got[7]
            rows.append((i, lvl, status))
            print(f"{i:2d}  level={lvl:3d}  status=0x{status:02X}  {got[:12].hex(' ')}")
        time.sleep(0.25)
finally:
    dev.close()

vals = [r[1] for r in rows if len(r) > 1 and r[1] is not None]
if vals:
    from collections import Counter
    print("\n分布:", dict(Counter(vals)))
    print("最小/最大:", min(vals), max(vals))
    sts = [r[2] for r in rows if len(r) > 2]
    print("status 分布:", dict(Counter(sts)))
