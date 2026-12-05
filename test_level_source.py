# -*- coding: utf-8 -*-
"""test_level_source.py —— 电量来源选择的单元测试

达尔优固件在满电附近会把百分比锁死（实测 4140 mV 仍报 100%），所以电池态改用
电压换算；充电态两个来源都不可信，沿用拔线前的估计。
"""
import battery_core as bc


def check(name, got, want):
    ok = got == want
    print(f"  {'通过' if ok else '未通过'}  {name}: got={got} want={want}")
    return ok


def main():
    ok = []

    print("电压曲线单调性：")
    vals = [bc.soc_from_mv(mv) for mv in range(3300, 4250, 10)]
    ok.append(check("随电压升高不下降", all(a <= b for a, b in zip(vals, vals[1:])), True))
    ok.append(check("4.20V 及以上 = 100", bc.soc_from_mv(4250), 100))
    ok.append(check("3.30V 及以下 = 1", bc.soc_from_mv(3200), 1))
    ok.append(check("4.14V 约 95", bc.soc_from_mv(4140), 95))
    ok.append(check("4.00V 约 83", bc.soc_from_mv(4000), 83))
    ok.append(check("3.70V 约 43", bc.soc_from_mv(3700), 43))

    print("显示来源：")
    ok.append(check("电池态用电压，不看设备自报",
                    bc.pick_level(100, 4140, False, None), 95))
    ok.append(check("设备自报偏高时以电压为准",
                    bc.pick_level(100, 4000, False, None), 83))
    ok.append(check("无电压时退回设备自报",
                    bc.pick_level(77, None, False, None), 77))
    ok.append(check("充电时保持拔线前的估计",
                    bc.pick_level(95, 4185, True, 60), 60))
    ok.append(check("充电且设备报满 = 充满",
                    bc.pick_level(100, 4199, True, 60), 100))
    ok.append(check("充电且无历史时退回设备自报",
                    bc.pick_level(88, 4185, True, None), 88))

    print("键盘（无电压字段）不受影响：")
    ok.append(check("无电压时保持原值", bc.pick_level(41, None, False, None), 41))

    print()
    print("全部通过" if all(ok) else "有未通过项")
    return 0 if all(ok) else 1


if __name__ == "__main__":
    raise SystemExit(main())
