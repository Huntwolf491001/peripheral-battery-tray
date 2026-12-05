# -*- coding: utf-8 -*-
"""
scan_hid.py —— 阶段一：HID 设备枚举
用途：列出系统全部 HID 接口的 VID / PID / 厂商 / 产品名 / usage_page / usage / 接口号，
      并把原始结果落盘成 scan_result.json 供后续协议探测复用。

运行： python scan_hid.py [--json]
"""
import sys
import json
import argparse
from collections import defaultdict

try:
    import hid
except ImportError:
    sys.exit("缺少 hidapi，请先执行: pip install hidapi")


def fmt(s):
    if s is None:
        return "-"
    if isinstance(s, str) and s.strip() == "":
        return "-"
    return s


def is_vendor_defined(usage_page):
    try:
        return int(usage_page) >= 0xFF00
    except Exception:
        return False


def collect():
    devices = hid.enumerate()
    rows = []
    for d in devices:
        rows.append({
            "path": d.get("path", b"").decode("utf-8", "replace")
            if isinstance(d.get("path"), (bytes, bytearray)) else str(d.get("path")),
            "vendor_id": d.get("vendor_id"),
            "product_id": d.get("product_id"),
            "release_number": d.get("release_number"),
            "manufacturer_string": d.get("manufacturer_string"),
            "product_string": d.get("product_string"),
            "serial_number": d.get("serial_number"),
            "usage_page": d.get("usage_page"),
            "usage": d.get("usage"),
            "interface_number": d.get("interface_number"),
        })
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true", help="只输出 JSON，不打印表格")
    args = ap.parse_args()

    rows = collect()

    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return

    print("=" * 118)
    print(f"系统 HID 接口总数: {len(rows)}")
    print("=" * 118)

    # ---- 表 1：全部接口 ----
    header = f"{'VID':>6} {'PID':>6}  {'厂商':<22} {'产品名':<32} {'UP':>6} {'U':>5} {'IF':>3}"
    print("\n[表1] 全部 HID 接口")
    print(header)
    print("-" * 118)
    for r in sorted(rows, key=lambda x: (x["vendor_id"] or 0, x["product_id"] or 0,
                                         x["usage_page"] or 0, x["usage"] or 0)):
        print(f"{r['vendor_id']:#06x} {r['product_id']:#06x}  "
              f"{fmt(r['manufacturer_string'])[:22]:<22} "
              f"{fmt(r['product_string'])[:32]:<32} "
              f"{fmt(r['usage_page']):>6} {fmt(r['usage']):>5} "
              f"{fmt(r['interface_number']):>3}")

    # ---- 表 2：按 VID/PID 归组 ----
    groups = defaultdict(list)
    for r in rows:
        groups[(r["vendor_id"], r["product_id"])].append(r)

    print("\n[表2] 按 VID/PID 归组（每组列出接口与 usage_page）")
    print("-" * 118)
    for (vid, pid), items in sorted(groups.items(), key=lambda kv: (kv[0][0] or 0, kv[0][1] or 0)):
        name = next((fmt(i["product_string"]) for i in items
                     if i["product_string"] and i["product_string"] != "-"), "-")
        mfg = next((fmt(i["manufacturer_string"]) for i in items
                    if i["manufacturer_string"] and i["manufacturer_string"] != "-"), "-")
        print(f"{vid:#06x}:{pid:#06x}  {mfg} / {name}   共 {len(items)} 个接口")
        for i in items:
            tag = "  <-- Vendor-Defined" if is_vendor_defined(i["usage_page"]) else ""
            print(f"      UP={fmt(i['usage_page']):>5} U={fmt(i['usage']):>4} "
                  f"IF={fmt(i['interface_number']):>2}  {i['path']}{tag}")

    # ---- 表 3：厂商自定义接口 ----
    vendor = [r for r in rows if is_vendor_defined(r["usage_page"])]
    print(f"\n[表3] Vendor-Defined 接口 (usage_page >= 0xFF00)：{len(vendor)} 个")
    print("-" * 118)
    if not vendor:
        print("(无)")
    for r in vendor:
        print(f"{r['vendor_id']:#06x}:{r['product_id']:#06x}  "
              f"UP={r['usage_page']:#06x} U={r['usage']:#06x} IF={fmt(r['interface_number'])}  "
              f"{fmt(r['product_string'])[:30]}")

    # ---- 落盘 ----
    with open("scan_result.json", "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)
    print("\n原始结果已写入 scan_result.json")


if __name__ == "__main__":
    main()
