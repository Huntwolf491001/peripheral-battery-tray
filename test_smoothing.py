# -*- coding: utf-8 -*-
"""test_smoothing.py —— 电量抖动抑制的离线验证

用实测到的真实抖动序列（达尔优 95/100 每 3~4 次交替一组）验证：
抖动时显示值不动，真实变化时又能跟上。
"""
import random
import battery_core as bc


class S:
    def __init__(self, value=None):
        self.value = value
        self.raw = None
        self.hold = 0


def run(name, seq, charging=True, start=None, expect=None):
    st = S(start)
    out = [bc.smooth_level(st, v, charging) for v in seq]
    changes = sum(1 for a, b in zip(out, out[1:]) if a != b)
    print(f"{name}")
    print(f"  显示 {out}")
    print(f"  变化 {changes} 次   终值 {out[-1]}   取值 {sorted(set(out))}")
    if expect is not None:
        print(f"  {'通过' if changes <= expect else '未通过'}（允许变化 ≤ {expect} 次）")
    print()
    return out


run("① 充电抖动 95/100（实测模式，26 次轮询 ≈ 78 分钟）",
    [100] * 3 + [95] * 3 + [100] * 3 + [95] * 4 +
    [100] * 3 + [95] * 2 + [100] * 2 + [95] * 4, charging=True, expect=0)

random.seed(7)
run("② 充电抖动 · 随机 40 次（最坏情况）",
    [random.choice([95, 100]) for _ in range(40)], charging=True, expect=0)

random.seed(3)
run("③ 放电抖动 · 随机 40 次", [random.choice([95, 100]) for _ in range(40)],
    charging=False, expect=0)

slow, v = [], 100
while v >= 60:
    slow += [v] * 3
    v -= 1
run("④ 缓慢放电 100→60（每 3 次轮询掉 1%，应无缝跟随）", slow, charging=False, expect=99)

run("⑤ 突降 100→40（重校准，应立即采纳）", [100, 100, 40, 40], charging=False, expect=1)

run("⑥ 低电量真实下降 22→18（应逐点跟随）", [22, 21, 20, 19, 18], charging=False, expect=9)

run("⑦ 充电爬升 20→26（应逐点跟随，不滞后）", [20, 21, 22, 23, 24, 25, 26],
    charging=True, expect=9)

run("⑧ 充电标志卡死（一直报充电但电量在掉）—— 应能自行脱困",
    [95] * 12, charging=True, start=100, expect=1)

print("=" * 68)
print("判定：抖动场景显示值必须完全不动；真实变化必须逐点跟上。")
