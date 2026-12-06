# -*- coding: utf-8 -*-
"""
bt_headset.py —— 蓝牙耳机电量读取（走 SetupAPI 设备属性，不碰 HID）

为什么不用 WinRT / BLE GATT：
  蓝牙耳机是经典蓝牙音频设备，不是 HID，也不是 BLE 设备。WinRT 的
  `DeviceInformation` 把 `{A35996AB-...} 19` 这类标准电量键一律返回 None，
  BLE GATT Battery Service (0x180F) 更是压根不存在——实测 EDIFIER W820NB
  没有任何 BLE 对象，iQOO TWS 2 有 16 个 GATT 服务但没有 0x180F。

Windows 自己是怎么拿到电量的：
  蓝牙音频设备通过 HFP（Hands-Free Profile，UUID 0x111E）向主机上报电池
  指示，Windows 把它写进该设备节点的设备属性里：

      DEVPKEY  {104EA319-6EE2-4701-BD47-8DDBF425BBE5} pid=2  (UINT32, 0~100)

  这个键挂在 `BTHENUM\\{0000111E-...}_...&<MAC>_C00000000` 节点上（名称形如
  「xxx Hands-Free AG」）。读它**不需要管理员权限**——之前用注册表
  `Properties` 子键失败（WinError 5）是因为注册表那条路要提权，SetupAPI 这条
  不用。

  实测：EDIFIER W820NB 三金标版（MAC C8:24:78:F5:09:0D）已连接时返回 100，
  与「设置 → 蓝牙」详情页显示的数值一致；iQOO TWS 2 未连接，该属性不存在。

  设备断开连接后节点/属性会消失，所以「读不到」= 未连接，而不是电量未知。
"""
import ctypes
import re
from ctypes import wintypes as wt

DIGCF_PRESENT = 0x02
DIGCF_ALLCLASSES = 0x04
SPDRP_FRIENDLYNAME = 0x0000000C
SPDRP_DEVICEDESC = 0x00000000
ERROR_INSUFFICIENT_BUFFER = 122
DEVPROPTYPE_UINT32 = 0x00000003

# DEVPKEY：Windows 写入的电池电量百分比
BATTERY_FMTID = (0x104EA319, 0x6EE2, 0x4701, (0xBD, 0x47, 0x8D, 0xDB, 0xF4, 0x25, 0xBB, 0xE5))
BATTERY_PID = 2

# 实例 ID 里取 MAC：必须由 _ & \ 包围，避免误匹配 GUID 末段（GUID 段由 - 分隔）
_MAC_RE = re.compile(r"[_&\\]([0-9A-F]{12})(?=[_\\]|$)", re.IGNORECASE)

# 节点友好名里这些后缀是 Windows 拼上去的，取干净名字时要剥掉
_NAME_TAIL = (" Hands-Free AG", " Hands-Free", " Avrcp 传输", " Avrcp Transport")


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", wt.DWORD), ("Data2", wt.WORD), ("Data3", wt.WORD),
                ("Data4", ctypes.c_ubyte * 8)]


class _DEVPROPKEY(ctypes.Structure):
    _fields_ = [("fmtid", _GUID), ("pid", wt.ULONG)]


class _SP_DEVINFO_DATA(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("ClassGuid", _GUID),
                ("DevInst", wt.DWORD), ("Reserved", ctypes.c_void_p)]


_setupapi = None
_battery_key = None


def _init():
    """延迟加载 setupapi 并声明签名（导入本模块不应在非 Windows 上炸掉）"""
    global _setupapi, _battery_key
    if _setupapi is not None:
        return _setupapi is not False
    try:
        s = ctypes.WinDLL("setupapi", use_last_error=True)
    except Exception:
        _setupapi = False
        return False

    s.SetupDiGetClassDevsW.restype = wt.HANDLE
    s.SetupDiGetClassDevsW.argtypes = [ctypes.POINTER(_GUID), wt.LPCWSTR, wt.HWND, wt.DWORD]
    s.SetupDiEnumDeviceInfo.restype = wt.BOOL
    s.SetupDiEnumDeviceInfo.argtypes = [wt.HANDLE, wt.DWORD, ctypes.POINTER(_SP_DEVINFO_DATA)]
    s.SetupDiGetDeviceInstanceIdW.restype = wt.BOOL
    s.SetupDiGetDeviceInstanceIdW.argtypes = [wt.HANDLE, ctypes.POINTER(_SP_DEVINFO_DATA),
                                             wt.LPWSTR, wt.DWORD, ctypes.POINTER(wt.DWORD)]
    s.SetupDiGetDeviceRegistryPropertyW.restype = wt.BOOL
    s.SetupDiGetDeviceRegistryPropertyW.argtypes = [
        wt.HANDLE, ctypes.POINTER(_SP_DEVINFO_DATA), wt.DWORD, ctypes.POINTER(wt.DWORD),
        ctypes.POINTER(wt.BYTE), wt.DWORD, ctypes.POINTER(wt.DWORD)]
    s.SetupDiGetDevicePropertyW.restype = wt.BOOL
    s.SetupDiGetDevicePropertyW.argtypes = [
        wt.HANDLE, ctypes.POINTER(_SP_DEVINFO_DATA), ctypes.POINTER(_DEVPROPKEY),
        ctypes.POINTER(wt.ULONG), ctypes.POINTER(wt.BYTE), wt.DWORD,
        ctypes.POINTER(wt.DWORD), wt.DWORD]
    s.SetupDiDestroyDeviceInfoList.restype = wt.BOOL
    s.SetupDiDestroyDeviceInfoList.argtypes = [wt.HANDLE]

    key = _DEVPROPKEY()
    d1, d2, d3, d4 = BATTERY_FMTID
    key.fmtid.Data1, key.fmtid.Data2, key.fmtid.Data3 = d1, d2, d3
    key.fmtid.Data4 = (ctypes.c_ubyte * 8)(*d4)
    key.pid = BATTERY_PID

    _setupapi, _battery_key = s, key
    return True


def _instance_id(h, did):
    buf = ctypes.create_unicode_buffer(512)
    need = wt.DWORD(0)
    if not _setupapi.SetupDiGetDeviceInstanceIdW(h, ctypes.byref(did), buf, 512,
                                                 ctypes.byref(need)):
        return ""
    return buf.value


def _friendly_name(h, did):
    buf = (wt.BYTE * 2048)()
    need = wt.DWORD(0)
    typ = wt.DWORD(0)
    for prop in (SPDRP_FRIENDLYNAME, SPDRP_DEVICEDESC):
        if _setupapi.SetupDiGetDeviceRegistryPropertyW(
                h, ctypes.byref(did), prop, ctypes.byref(typ), buf, 2048,
                ctypes.byref(need)):
            txt = bytes(buf)[: need.value or 0].decode("utf-16-le", "ignore").split("\0")[0]
            if txt:
                return txt
    return ""


def _battery(h, did):
    """读电量属性；不存在（非连接态 / 设备不上报）时返回 None

    注意：SetupDiGetDevicePropertyW 成功时 RequiredSize 会填成 1 而不是 4，
    不能拿它当长度校验——只认返回值和 PropertyType。
    """
    typ = wt.ULONG(0)
    buf = (wt.BYTE * 4)()
    need = wt.DWORD(0)
    ok = _setupapi.SetupDiGetDevicePropertyW(h, ctypes.byref(did),
                                            ctypes.byref(_battery_key),
                                            ctypes.byref(typ), buf, 4,
                                            ctypes.byref(need), 0)
    if not ok:
        return None
    if (typ.value & 0xFFF) not in (DEVPROPTYPE_UINT32, 0x00000002):  # UINT32 / SINT32
        return None
    v = int.from_bytes(bytes(buf)[:4], "little", signed=False)
    return v if 0 <= v <= 100 else None


def _mac_of(inst):
    m = _MAC_RE.search(inst or "")
    return m.group(1).upper() if m else None


def _clean_name(name):
    for tail in _NAME_TAIL:
        if name.endswith(tail):
            return name[: -len(tail)].strip()
    return name


def read_headsets():
    """扫描当前在线的蓝牙音频设备，返回 {MAC: {'name': str, 'battery': int}}

    只收录「带电量属性」的设备，所以断连的耳机不会出现在结果里。
    任何环节出错都返回空字典，绝不抛异常——轮询线程不能被读蓝牙拖死。
    """
    if not _init():
        return {}
    out = {}
    h = _setupapi.SetupDiGetClassDevsW(None, None, None, DIGCF_ALLCLASSES | DIGCF_PRESENT)
    if not h or h == wt.HANDLE(-1).value:
        return {}
    try:
        idx = 0
        while True:
            did = _SP_DEVINFO_DATA()
            did.cbSize = ctypes.sizeof(_SP_DEVINFO_DATA)
            if not _setupapi.SetupDiEnumDeviceInfo(h, idx, ctypes.byref(did)):
                break
            idx += 1
            inst = _instance_id(h, did)
            if "BTH" not in inst.upper():
                continue
            mac = _mac_of(inst)
            if not mac:
                continue
            name = _friendly_name(h, did)
            level = _battery(h, did)
            if level is None:
                continue
            ent = out.setdefault(mac, {"name": "", "battery": level})
            ent["battery"] = max(ent["battery"], level)
            # BTHENUM\DEV_<MAC> 是设备主节点，它的名字最干净，优先采用
            if inst.upper().startswith("BTHENUM\\DEV_") or not ent["name"]:
                ent["name"] = _clean_name(name) or ent["name"]
    except Exception:
        return out
    finally:
        try:
            _setupapi.SetupDiDestroyDeviceInfoList(h)
        except Exception:
            pass
    return out


if __name__ == "__main__":
    res = read_headsets()
    if not res:
        print("没有读到任何带电量的蓝牙音频设备（耳机未连接？）")
    for mac, info in res.items():
        print(f"{mac}  {info['battery']:>3}%  {info['name']}")
