# -*- coding: utf-8 -*-
"""dump_btncaps.py —— 用 HidP_GetButtonCaps 读取集合内各报表的 ReportID / 位域 / 用途范围"""
import ctypes, sys
from ctypes import wintypes as wt
import dump_caps as D

class HIDP_BUTTON_CAPS(ctypes.Structure):
    _fields_ = [
        ("UsagePage", wt.USHORT), ("ReportID", ctypes.c_ubyte),
        ("IsAlias", ctypes.c_ubyte), ("BitField", wt.USHORT),
        ("LinkCollection", wt.USHORT), ("LinkUsage", wt.USHORT),
        ("LinkUsagePage", wt.USHORT), ("IsRange", ctypes.c_ubyte),
        ("IsStringRange", ctypes.c_ubyte), ("IsDesignatorRange", ctypes.c_ubyte),
        ("IsAbsolute", ctypes.c_ubyte), ("Reserved", wt.ULONG * 10),
        ("u", D._U),
    ]

D.hid.HidP_GetButtonCaps.argtypes = [ctypes.c_int, ctypes.POINTER(HIDP_BUTTON_CAPS),
                                     ctypes.POINTER(wt.USHORT), ctypes.c_void_p]

def get_btn_caps(pp, rtype, count):
    if not count: return []
    size = ctypes.sizeof(HIDP_BUTTON_CAPS) * max(count, 4) + 64
    arr = (HIDP_BUTTON_CAPS * (size // ctypes.sizeof(HIDP_BUTTON_CAPS)))()
    ln = wt.USHORT(size)
    st = D.hid.HidP_GetButtonCaps(rtype, arr, ctypes.byref(ln), pp)
    if st != 0x00110000:
        print("   status", hex(st)); return []
    return list(arr[:ln.value // ctypes.sizeof(HIDP_BUTTON_CAPS)])

def main():
    flt = sys.argv[1].lower() if len(sys.argv) > 1 else None
    for path in D.get_interface_paths():
        if flt and flt not in path.lower(): continue
        h = D.kernel32.CreateFileW(path, 0, 3, None, 3, 0, None)
        if h == D.INVALID_HANDLE_VALUE: continue
        pp = ctypes.c_void_p()
        if not D.hid.HidD_GetPreparsedData(h, ctypes.byref(pp)):
            D.kernel32.CloseHandle(h); continue
        caps = D.HIDP_CAPS(); D.hid.HidP_GetCaps(pp, ctypes.byref(caps))
        print("="*96)
        print(f"{path}\n  UsagePage=0x{caps.UsagePage:04X} Usage=0x{caps.Usage:04X}  "
              f"In={caps.InputReportByteLength} Out={caps.OutputReportByteLength} Feat={caps.FeatureReportByteLength}")
        for rt, nm, cnt in ((0,"Input",caps.NumberInputButtonCaps),(1,"Output",caps.NumberOutputButtonCaps),(2,"Feature",caps.NumberFeatureButtonCaps)):
            bc = get_btn_caps(pp, rt, cnt)
            for b in bc:
                u = b.u.Range.UsageMin if b.IsRange else b.u.NotRange.Usage
                umax = f"..0x{b.u.Range.UsageMax:04X}" if b.IsRange else ""
                print(f"   {nm:<7} RID=0x{b.ReportID:02X} UP=0x{b.UsagePage:04X} U=0x{u:04X}{umax:<7} "
                      f"BitField=0x{b.BitField:04X} LinkUsage=0x{b.LinkUsage:04X}")
        D.hid.HidD_FreePreparsedData(pp); D.kernel32.CloseHandle(h)

main()
