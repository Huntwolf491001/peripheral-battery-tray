# -*- coding: utf-8 -*-
"""
test_bt_headset.py —— 蓝牙耳机读取逻辑的离线测试

不连真耳机：把 bt_headset.read_headsets 换掉，只验证
  1) MAC / 名称解析（纯函数）
  2) refresh_headset 的成功、未连接、无效读数三条分支
  3) 「绝不显示 0%」这条底线
失败时以非零码退出。
"""
import sys

import battery_core as bc
import bt_headset

FAILS = []


def check(cond, msg):
    if not cond:
        FAILS.append(msg)
        print("  FAIL:", msg)
    else:
        print("  ok  :", msg)


def state_for(mac="C8:24:78:F5:09:0D"):
    return bc.DeviceState("headset", {"label": "耳机", "protocol": "bt_headset", "mac": mac}, None)


def test_mac_parse():
    print("[MAC 解析]")
    # 真实实例 ID：MAC 由 & 与 _ 包围
    real = (r"BTHENUM\{0000111E-0000-1000-8000-00805F9B34FB}_VID&000102B0_PID&0000"
            r"\7&27C67765&0&C82478F5090D_C00000000")
    check(bt_headset._mac_of(real) == "C82478F5090D", "HFP 节点能取出 MAC")
    check(bt_headset._mac_of(r"BTHENUM\DEV_C82478F5090D\7&27C67765&0&BLUETOOTHDEVICE_C82478F5090D")
          == "C82478F5090D", "DEV_ 主节点能取出 MAC")
    # GUID 末段恰好也是 12 位十六进制，不能被误当成 MAC
    only_guid = r"BTHENUM\{0000111E-0000-1000-8000-00805F9B34FB}"
    check(bt_headset._mac_of(only_guid) is None, "GUID 末段不会被误判成 MAC")
    check(bt_headset._mac_of("") is None, "空串返回 None")


def test_name_clean():
    print("[名称清理]")
    check(bt_headset._clean_name("EDIFIER W820NB三金标版 Hands-Free AG")
          == "EDIFIER W820NB三金标版", "剥掉 Hands-Free AG 后缀")
    check(bt_headset._clean_name("EDIFIER W820NB三金标版 Avrcp 传输")
          == "EDIFIER W820NB三金标版", "剥掉 Avrcp 传输 后缀")
    check(bt_headset._clean_name("EDIFIER W820NB三金标版")
          == "EDIFIER W820NB三金标版", "本来就没有后缀时保持原样")


def test_refresh_ok():
    print("[读取成功]")
    bt_headset.read_headsets = lambda: {"C82478F5090D": {"name": "EDIFIER", "battery": 73}}
    st = state_for()
    ok = bc.refresh_headset(st, {})
    check(ok is True and st.ok and st.value == 73, "读到 73% 并标记成功")
    check(st.charging is False, "蓝牙耳机不报充电状态")
    check(st.reason == "", "成功时原因清空")


def test_refresh_mac_match():
    print("[MAC 过滤]")
    bt_headset.read_headsets = lambda: {
        "C82478F5090D": {"name": "EDIFIER", "battery": 73},
        "1C7A43858B8B": {"name": "iQOO", "battery": 20},
    }
    st = state_for("1C:7A:43:85:8B:8B")
    bc.refresh_headset(st, {})
    check(st.value == 20, "按配置的 MAC 挑设备（冒号写法也认）")

    st2 = state_for("AA:BB:CC:DD:EE:FF")
    ok = bc.refresh_headset(st2, {})
    check(ok is False and st2.reason == "该耳机无电量数据", "配置里没有的 MAC 判为无数据")


def test_refresh_disconnected():
    print("[未连接]")
    bt_headset.read_headsets = lambda: {}
    st = state_for()
    st.value = 88
    ok = bc.refresh_headset(st, {})
    check(ok is False and st.reason == "未连接", "读不到属性 = 耳机未连接")
    check(st.value == 88, "保留上次有效值，不清零")


def test_refresh_zero_and_bad():
    print("[无效读数]")
    bt_headset.read_headsets = lambda: {"C82478F5090D": {"name": "EDIFIER", "battery": 0}}
    st = state_for()
    st.value = 88
    ok = bc.refresh_headset(st, {})
    check(ok is False and st.reason == "无效读数" and st.value == 88,
          "Windows 报 0 时拒绝采纳，沿用旧值（绝不显示 0%）")

    bt_headset.read_headsets = lambda: {"C82478F5090D": {"name": "EDIFIER", "battery": 255}}
    st = state_for()
    ok = bc.refresh_headset(st, {})
    check(ok is False, "越界值被拒绝")


def test_read_error():
    print("[读取异常]")
    def boom():
        raise OSError("setupapi 挂了")
    bt_headset.read_headsets = boom
    st = state_for()
    ok = bc.refresh_headset(st, {})
    check(ok is False and st.reason == "蓝牙读取异常", "底层抛异常时不拖垮轮询线程")


if __name__ == "__main__":
    test_mac_parse()
    test_name_clean()
    test_refresh_ok()
    test_refresh_mac_match()
    test_refresh_disconnected()
    test_refresh_zero_and_bad()
    test_read_error()
    print()
    if FAILS:
        print("失败 %d 项：" % len(FAILS))
        for f in FAILS:
            print("  -", f)
        sys.exit(1)
    print("全部通过")
