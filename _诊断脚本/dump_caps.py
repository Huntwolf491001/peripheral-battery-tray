# -*- coding: utf-8 -*-
"""
dump_caps.py —— 阶段一补强：读取每个 HID 集合的报表能力（HIDP_CAPS / HIDP_VALUE_CAPS）
目的：不做任何写入，直接问系统「这个集合里有哪些 report ID、各多少字节、位宽多少」，
      为后续精准构造电量查询报文提供依据。

依赖：纯 ctypes + Win32 API（hid.dll / setupapi.dll），不需要 hidapi。
运行： python dump_caps.py [VID_HEX] [PID_HEX]
"""
import ctypes
import sys
from ctypes import wintypes as wt

hid = ctypes.WinDLL("hid.dll")
setupapi = ctypes.WinDLL("setupapi.dll")
kernel32 = ctypes.WinDLL("kernel32.dll")

DIGCF_PRESENT = 0x00000002
DIGCF_DEVICEINTERFACE = 0x00000010
GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 0x00000001
FILE_SHARE_WRITE = 0x00000002
OPEN_EXISTING = 3
INVALID_HANDLE_VALUE = wt.HANDLE(-1).value

HidP_Input, HidP_Output, HidP_Feature = 0, 1, 2
REPORT_TYPE_NAME = {0: "Input", 1: "Output", 2: "Feature"}


class GUID(ctypes.Structure):
    _fields_ = [("Data1", wt.DWORD), ("Data2", wt.WORD), ("Data3", wt.WORD),
                ("Data4", ctypes.c_ubyte * 8)]


class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("InterfaceClassGuid", GUID),
                ("Flags", wt.DWORD), ("Reserved", ctypes.POINTER(wt.ULONG))]


class SP_DEVICE_INTERFACE_DETAIL_DATA_W(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("DevicePath", ctypes.c_wchar * 1024)]


class HIDP_CAPS(ctypes.Structure):
    _fields_ = [
        ("Usage", wt.USHORT),
        ("UsagePage", wt.USHORT),
        ("InputReportByteLength", wt.USHORT),
        ("OutputReportByteLength", wt.USHORT),
        ("FeatureReportByteLength", wt.USHORT),
        ("Reserved", wt.USHORT * 17),
        ("NumberLinkCollectionNodes", wt.USHORT),
        ("NumberInputButtonCaps", wt.USHORT),
        ("NumberInputValueCaps", wt.USHORT),
        ("NumberInputDataIndices", wt.USHORT),
        ("NumberOutputButtonCaps", wt.USHORT),
        ("NumberOutputValueCaps", wt.USHORT),
        ("NumberOutputDataIndices", wt.USHORT),
        ("NumberFeatureButtonCaps", wt.USHORT),
        ("NumberFeatureValueCaps", wt.USHORT),
        ("NumberFeatureDataIndices", wt.USHORT),
    ]


class _Range(ctypes.Structure):
    _fields_ = [("UsageMin", wt.USHORT), ("UsageMax", wt.USHORT),
                ("StringMin", wt.USHORT), ("StringMax", wt.USHORT),
                ("DesignatorMin", wt.USHORT), ("DesignatorMax", wt.USHORT),
                ("DataIndexMin", wt.USHORT), ("DataIndexMax", wt.USHORT)]


class _NotRange(ctypes.Structure):
    _fields_ = [("Usage", wt.USHORT), ("Reserved1", wt.USHORT),
                ("StringIndex", wt.USHORT), ("Reserved2", wt.USHORT),
                ("DesignatorIndex", wt.USHORT), ("Reserved3", wt.USHORT),
                ("DataIndex", wt.USHORT), ("Reserved4", wt.USHORT)]


class _U(ctypes.Union):
    _fields_ = [("Range", _Range), ("NotRange", _NotRange)]


class HIDP_VALUE_CAPS(ctypes.Structure):
    _fields_ = [
        ("UsagePage", wt.USHORT), ("ReportID", ctypes.c_ubyte),
        ("IsAlias", ctypes.c_ubyte), ("BitField", wt.USHORT),
        ("LinkCollection", wt.USHORT), ("LinkUsage", wt.USHORT),
        ("LinkUsagePage", wt.USHORT), ("IsRange", ctypes.c_ubyte),
        ("IsStringRange", ctypes.c_ubyte), ("IsDesignatorRange", ctypes.c_ubyte),
        ("IsAbsolute", ctypes.c_ubyte), ("HasNull", ctypes.c_ubyte),
        ("Reserved", ctypes.c_ubyte), ("BitSize", wt.USHORT),
        ("ReportCount", wt.USHORT), ("Reserved2", wt.USHORT * 5),
        ("UnitsExp", wt.ULONG), ("Units", wt.ULONG),
        ("LogicalMin", wt.LONG), ("LogicalMax", wt.LONG),
        ("PhysicalMin", wt.LONG), ("PhysicalMax", wt.LONG),
        ("u", _U),
    ]


HIDP_STATUS_SUCCESS = 0x00110000
HIDP_STATUS_BUFFER_TOO_SMALL = 0xC0110007

setupapi.SetupDiGetClassDevsW.restype = wt.HANDLE
setupapi.SetupDiGetClassDevsW.argtypes = [ctypes.POINTER(GUID), wt.LPCWSTR, wt.HWND, wt.DWORD]
setupapi.SetupDiEnumDeviceInterfaces.argtypes = [
    wt.HANDLE, ctypes.c_void_p, ctypes.POINTER(GUID), wt.DWORD, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA)]
setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [
    wt.HANDLE, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA),
    ctypes.POINTER(SP_DEVICE_INTERFACE_DETAIL_DATA_W), wt.DWORD,
    ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
setupapi.SetupDiDestroyDeviceInfoList.argtypes = [wt.HANDLE]

kernel32.CreateFileW.restype = wt.HANDLE
kernel32.CreateFileW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.c_void_p,
                                 wt.DWORD, wt.DWORD, wt.HANDLE]
kernel32.CloseHandle.argtypes = [wt.HANDLE]

hid.HidD_GetPreparsedData.argtypes = [wt.HANDLE, ctypes.POINTER(ctypes.c_void_p)]
hid.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.POINTER(HIDP_CAPS)]
hid.HidP_GetValueCaps.argtypes = [ctypes.c_int, ctypes.POINTER(HIDP_VALUE_CAPS),
                                  ctypes.POINTER(wt.USHORT), ctypes.c_void_p]
hid.HidD_GetProductString.argtypes = [wt.HANDLE, ctypes.c_wchar_p, wt.ULONG]
hid.HidD_GetManufacturerString.argtypes = [wt.HANDLE, ctypes.c_wchar_p, wt.ULONG]


def get_interface_paths():
    guid = GUID(0x4D1E55B2, 0xF16F, 0x11CF,
                (ctypes.c_ubyte * 8)(0x88, 0xCB, 0x00, 0x11, 0x11, 0x00, 0x00, 0x30))
    h = setupapi.SetupDiGetClassDevsW(ctypes.byref(guid), None, None,
                                      DIGCF_PRESENT | DIGCF_DEVICEINTERFACE)
    if h == INVALID_HANDLE_VALUE:
        raise OSError("SetupDiGetClassDevs 失败")
    paths, idx = [], 0
    idd = SP_DEVICE_INTERFACE_DATA()
    idd.cbSize = ctypes.sizeof(idd)
    while setupapi.SetupDiEnumDeviceInterfaces(h, None, ctypes.byref(guid), idx,
                                               ctypes.byref(idd)):
        need = wt.DWORD(0)
        setupapi.SetupDiGetDeviceInterfaceDetailW(h, ctypes.byref(idd), None, 0,
                                                  ctypes.byref(need), None)
        buf = SP_DEVICE_INTERFACE_DETAIL_DATA_W()
        buf.cbSize = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
        if setupapi.SetupDiGetDeviceInterfaceDetailW(h, ctypes.byref(idd), ctypes.byref(buf),
                                                     ctypes.sizeof(buf), ctypes.byref(need), None):
            paths.append(buf.DevicePath)
        idx += 1
    setupapi.SetupDiDestroyDeviceInfoList(h)
    return paths


def value_caps(preparsed, rtype, count):
    if not count:
        return []
    size = ctypes.sizeof(HIDP_VALUE_CAPS) * max(count, 8) + 64
    while size < 1024 * 256:
        arr = (HIDP_VALUE_CAPS * (size // ctypes.sizeof(HIDP_VALUE_CAPS)))()
        length = wt.USHORT(size)
        st = hid.HidP_GetValueCaps(rtype, arr, ctypes.byref(length), preparsed)
        if st == HIDP_STATUS_SUCCESS:
            n = length.value // ctypes.sizeof(HIDP_VALUE_CAPS)
            return list(arr[:n])
        if st == HIDP_STATUS_BUFFER_TOO_SMALL:
            size *= 2
            continue
        return []
    return []


def parse_path(path):
    """从设备接口路径里抠出 vid/pid（VID 与 PID 通常在同一段，需用正则）"""
    import re
    up = path.upper()
    m = re.search(r"VID_([0-9A-F]{4}).*?PID_([0-9A-F]{4})", up)
    if not m:
        return None, None
    return int(m.group(1), 16), int(m.group(2), 16)


def main():
    filt_vid = int(sys.argv[1], 16) if len(sys.argv) > 1 else None
    filt_pid = int(sys.argv[2], 16) if len(sys.argv) > 2 else None

    for path in get_interface_paths():
        vid, pid = parse_path(path)
        if filt_vid is not None and vid != filt_vid:
            continue
        if filt_pid is not None and pid != filt_pid:
            continue

        handle = kernel32.CreateFileW(path, GENERIC_READ | GENERIC_WRITE,
                                     FILE_SHARE_READ | FILE_SHARE_WRITE, None,
                                     OPEN_EXISTING, 0, None)
        if handle == INVALID_HANDLE_VALUE:
            handle = kernel32.CreateFileW(path, 0, FILE_SHARE_READ | FILE_SHARE_WRITE,
                                         None, OPEN_EXISTING, 0, None)
        if handle == INVALID_HANDLE_VALUE:
            print(f"\n[跳过] 无法打开: {path}")
            continue

        prod = ctypes.create_unicode_buffer(256)
        mfg = ctypes.create_unicode_buffer(256)
        hid.HidD_GetProductString(handle, prod, 512)
        hid.HidD_GetManufacturerString(handle, mfg, 512)

        pp = ctypes.c_void_p()
        if not hid.HidD_GetPreparsedData(handle, ctypes.byref(pp)):
            print(f"\n[跳过] HidD_GetPreparsedData 失败: {path}")
            kernel32.CloseHandle(handle)
            continue

        caps = HIDP_CAPS()
        hid.HidP_GetCaps(pp, ctypes.byref(caps))

        print("=" * 100)
        print(f"PATH   {path}")
        print(f"设备    {mfg.value} / {prod.value}")
        print(f"集合    UsagePage=0x{caps.UsagePage:04X} Usage=0x{caps.Usage:04X}")
        print(f"长度    Input={caps.InputReportByteLength}  "
              f"Output={caps.OutputReportByteLength}  "
              f"Feature={caps.FeatureReportByteLength}")
        print(f"计数    InBtn={caps.NumberInputButtonCaps} InVal={caps.NumberInputValueCaps} | "
              f"OutBtn={caps.NumberOutputButtonCaps} OutVal={caps.NumberOutputValueCaps} | "
              f"FeatBtn={caps.NumberFeatureButtonCaps} FeatVal={caps.NumberFeatureValueCaps} | "
              f"LinkColl={caps.NumberLinkCollectionNodes}")

        for rtype, nm, cnt in ((HidP_Input, "Input", caps.NumberInputValueCaps),
                               (HidP_Output, "Output", caps.NumberOutputValueCaps),
                               (HidP_Feature, "Feature", caps.NumberFeatureValueCaps)):
            caps_list = value_caps(pp, rtype, cnt)
            if not caps_list:
                continue
            print(f"  -- {nm} ValueCaps ({len(caps_list)}) --")
            for v in caps_list:
                usage = v.u.Range.UsageMin if v.IsRange else v.u.NotRange.Usage
                extra = f"..0x{v.u.Range.UsageMax:02X}" if v.IsRange else ""
                print(f"     RID={v.ReportID:<3} UP=0x{v.UsagePage:04X} "
                      f"U=0x{usage:04X}{extra:<6} BitSize={v.BitSize:<4} "
                      f"Count={v.ReportCount:<3} LogMin={v.LogicalMin:<6} LogMax={v.LogicalMax:<6} "
                      f"BitField=0x{v.BitField:04X}")

        hid.HidD_FreePreparsedData(pp)
        kernel32.CloseHandle(handle)


if __name__ == "__main__":
    main()
