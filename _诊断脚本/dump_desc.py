# -*- coding: utf-8 -*-
"""dump_desc.py —— 直接读取 HID 报表描述符（IOCTL_HID_GET_REPORT_DESCRIPTOR），确定 report ID 与报文结构"""
import ctypes, sys, re
from ctypes import wintypes as wt

setupapi = ctypes.WinDLL("setupapi.dll")
kernel32 = ctypes.WinDLL("kernel32.dll")
GUID_HID = None
IOCTL_HID_GET_REPORT_DESCRIPTOR = 0x000B0007

class GUID(ctypes.Structure):
    _fields_ = [("Data1", wt.DWORD), ("Data2", wt.WORD), ("Data3", wt.WORD), ("Data4", ctypes.c_ubyte*8)]

class SP_IF(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("InterfaceClassGuid", GUID), ("Flags", wt.DWORD), ("Reserved", ctypes.POINTER(wt.ULONG))]

class SP_DETAIL(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("DevicePath", ctypes.c_wchar*1024)]

setupapi.SetupDiGetClassDevsW.restype = wt.HANDLE
setupapi.SetupDiGetClassDevsW.argtypes = [ctypes.POINTER(GUID), wt.LPCWSTR, wt.HWND, wt.DWORD]
setupapi.SetupDiEnumDeviceInterfaces.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.POINTER(GUID), wt.DWORD, ctypes.POINTER(SP_IF)]
setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [wt.HANDLE, ctypes.POINTER(SP_IF), ctypes.POINTER(SP_DETAIL), wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
setupapi.SetupDiDestroyDeviceInfoList.argtypes = [wt.HANDLE]
kernel32.DeviceIoControl.argtypes = [wt.HANDLE, wt.DWORD, ctypes.c_void_p, wt.DWORD, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
kernel32.CreateFileW.restype = wt.HANDLE
kernel32.CreateFileW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.c_void_p, wt.DWORD, wt.DWORD, wt.HANDLE]

USAGE_PAGE_NAMES = {0x01:"Generic Desktop", 0x06:"Generic Device Controls", 0x07:"Keyboard", 0x0C:"Consumer", 0xFF00:"Vendor"}

def paths():
    g = GUID(0x4D1E55B2, 0xF16F, 0x11CF, (ctypes.c_ubyte*8)(0x88,0xCB,0x00,0x11,0x11,0x00,0x00,0x30))
    h = setupapi.SetupDiGetClassDevsW(ctypes.byref(g), None, None, 0x02|0x10)
    out, i = [], 0
    idd = SP_IF(); idd.cbSize = ctypes.sizeof(idd)
    while setupapi.SetupDiEnumDeviceInterfaces(h, None, ctypes.byref(g), i, ctypes.byref(idd)):
        need = wt.DWORD(0)
        setupapi.SetupDiGetDeviceInterfaceDetailW(h, ctypes.byref(idd), None, 0, ctypes.byref(need), None)
        buf = SP_DETAIL(); buf.cbSize = 8
        if setupapi.SetupDiGetDeviceInterfaceDetailW(h, ctypes.byref(idd), ctypes.byref(buf), ctypes.sizeof(buf), ctypes.byref(need), None):
            out.append(buf.DevicePath)
        i += 1
    setupapi.SetupDiDestroyDeviceInfoList(h)
    return out

def read_desc(path):
    h = kernel32.CreateFileW(path, 0, 3, None, 3, 0, None)
    if h == wt.HANDLE(-1).value:
        return None
    buf = ctypes.create_string_buffer(4096)
    ret = wt.DWORD(0)
    ok = kernel32.DeviceIoControl(h, IOCTL_HID_GET_REPORT_DESCRIPTOR, None, 0,
                                  buf, 4096, ctypes.byref(ret), None)
    kernel32.CloseHandle(h)
    if not ok or ret.value == 0:
        return None
    return buf.raw[:ret.value]

def parse(desc):
    """极简描述符解析：只提取 Usage Page / Report ID / Report Size / Count / Input|Output|Feature"""
    out = []
    i = 0
    usage_page = report_id = 0
    rsize = rcount = 0
    usage = None
    while i < len(desc):
        b = desc[i]
        if b == 0xFE:  # long item
            i += 3 + desc[i+1]; continue
        size = [0,1,2,4][b & 0x03]
        tag = b & 0xFC
        val = int.from_bytes(desc[i+1:i+1+size], "little") if size else 0
        if tag == 0x04: usage_page = val
        elif tag == 0x08: report_id = val
        elif tag == 0x74: rsize = val
        elif tag == 0x94: rcount = val
        elif tag == 0x08 and size == 1: usage = val
        elif tag in (0x80, 0x90, 0xB0):  # Input / Output / Feature
            kind = {0x80:"In", 0x90:"Out", 0xB0:"Feat"}[tag]
            out.append((kind, report_id, usage_page, rsize, rcount))
        i += 1 + size
    return out

if __name__ == "__main__":
    flt = sys.argv[1].lower() if len(sys.argv) > 1 else None
    for p in paths():
        if flt and flt not in p.lower():
            continue
        d = read_desc(p)
        print("="*96); print(p)
        if not d:
            print("  读取失败"); continue
        print(f"  描述符 {len(d)} 字节: {d.hex(' ')}")
        for kind, rid, up, rs, rc in parse(d):
            print(f"  {kind:>4}  RID=0x{rid:02X}  UsagePage=0x{up:04X}  "
                  f"ReportSize={rs}  Count={rc}  => {rs*rc//8} 字节负载")
