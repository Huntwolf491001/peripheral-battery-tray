# -*- coding: utf-8 -*-
"""看 95/100 交替时还有哪些字节在变，并核对电压字段"""
import sys, os, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import hid, battery_core as bc

cfg = bc.load_config(); d = cfg["devices"]["mouse"]
path = bc.find_path(d["vendor_id"], d["product_id"], d["path_marker"])
dev = hid.device(); dev.open_path(path)
rows = []
try:
    for i in range(40):
        bc.drain(dev, 64)
        dev.write(bc.build_dareu(4, 8))
        deadline = time.time() + 0.4
        got = None
        while time.time() < deadline:
            raw = dev.read(64, 100)
            if not raw: continue
            b = bytes(raw)
            if len(b) >= 9 and b[1] == 4:
                got = b; break
        if got:
            rows.append(got[:10])
        time.sleep(0.35)
finally:
    dev.close()

print(f"样本 {len(rows)}")
print("前10字节按位统计（值 -> 次数）：")
for idx in range(10):
    vals = {}
    for r in rows:
        if idx < len(r):
            vals[f"0x{r[idx]:02X}"] = vals.get(f"0x{r[idx]:02X}", 0) + 1
    print(f"  byte[{idx}] = {vals}")

print("\n电压（byte8|byte9<<8，小端）:")
for r in rows[:8]:
    mv = r[8] | (r[9] << 8)
    print(f"  level={r[6]:3d}  mv={mv}  ({mv/1000:.3f} V)")

# 相关性：level 变化时哪些字节跟着变
print("\nlevel==100 与 level==95 的字节差异：")
a = [r for r in rows if r[6] == 100]
b = [r for r in rows if r[6] == 95]
if a and b:
    for idx in range(10):
        sa = {r[idx] for r in a}; sb = {r[idx] for r in b}
        if sa != sb:
            print(f"  byte[{idx}]: 100时={[hex(x) for x in sa]} | 95时={[hex(x) for x in sb]}")
    print("  （未列出 = 两边完全一致）")
