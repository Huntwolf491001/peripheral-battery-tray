# -*- coding: utf-8 -*-
"""test_poll_gate.py —— 轮询触发条件的单元测试

三件事必须成立：
1. 手动刷新一定触发（不能被活动窗口的条件吞掉）；
2. 到点一定触发；
3. 用户刚动过键鼠、且某台设备超过间隔没新值时才补采；用户离开时不折腾设备。
"""
import importlib.machinery
import importlib.util
import time

import battery_core as bc


def load_app():
    loader = importlib.machinery.SourceFileLoader("trayapp", "tray.pyw")
    spec = importlib.util.spec_from_loader("trayapp", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod.App()


def check(name, got, want):
    ok = got == want
    print(f"  {'通过' if ok else '未通过'}  {name}: got={got} want={want}")
    return ok


def main():
    app = load_app()
    app.interval = 180
    app.active_gate = 30
    app.active_gap = 45
    now = time.time()

    # 让两台设备看起来都很旧
    for st in app.states.values():
        st.ts = now - 300

    print("模拟「用户空闲」：")
    bc.user_idle_seconds = lambda: 200
    ok1 = check("空闲且未到点 -> 不触发", app.should_poll(now, now - 10, now - 60), False)
    ok2 = check("空闲但到点 -> 触发", app.should_poll(now, now - 200, now - 60), True)

    print("模拟「用户刚动过」：")
    bc.user_idle_seconds = lambda: 5
    ok3 = check("活动窗口内补采 -> 触发", app.should_poll(now, now - 10, now - 60), True)
    ok4 = check("刚补过不久 -> 不触发", app.should_poll(now, now - 10, now - 5), False)

    # 设备都刚读过 -> 不需要补采
    for st in app.states.values():
        st.ts = now - 5
    ok5 = check("设备都很新 -> 不触发", app.should_poll(now, now - 10, now - 60), False)

    print("模拟「手动刷新」：")
    app.force_poll = True
    ok6 = check("手动刷新 -> 必然触发", app.should_poll(now, now - 1, now - 1), True)
    ok7 = check("触发后标志复位", app.should_poll(now, now - 1, now - 1), False)

    print("模拟「关闭活动补采」(active_gate=0)：")
    app.active_gate = 0
    for st in app.states.values():
        st.ts = now - 3000
    bc.user_idle_seconds = lambda: 0
    ok8 = check("关闭后不补采", app.should_poll(now, now - 10, now - 600), False)
    ok9 = check("关闭后仍按间隔触发", app.should_poll(now, now - 200, now - 600), True)

    allok = all([ok1, ok2, ok3, ok4, ok5, ok6, ok7, ok8, ok9])
    print()
    print("全部通过" if allok else "有未通过项")
    return 0 if allok else 1


if __name__ == "__main__":
    raise SystemExit(main())
