# -*- coding: utf-8 -*-
"""
test_cache_guard.py —— 休眠防归零逻辑的单元验证
覆盖：返回 0 / 超时 / 返回越界值 / 正常值 四种情况
"""
import time
import battery_core as bc

cfg = bc.load_config()
dcfg = cfg["devices"]["mouse"]

st = bc.DeviceState("mouse", dcfg, {"value": 88, "ts": time.time() - 60})
assert st.value == 88, "缓存值未载入"
print("初始:", st.value, "stale=", st.stale)

# 1) 设备返回 0 —— 必须被拒绝，保留 88
orig = bc.READERS["dareu_jm"]
bc.READERS["dareu_jm"] = lambda c, p: (0, {})
ok = bc.refresh_device(st, cfg)
print("返回0  ->", "ok=", ok, "value=", st.value, "stale=", st.stale, "reason=", st.reason)
assert ok is False and st.value == 88 and st.stale

# 2) 超时 —— 保留 88
def boom(c, p):
    raise TimeoutError("no reply")
bc.READERS["dareu_jm"] = boom
ok = bc.refresh_device(st, cfg)
print("超时    ->", "ok=", ok, "value=", st.value, "stale=", st.stale, "reason=", st.reason)
assert ok is False and st.value == 88 and st.stale

# 3) 越界值 200 —— 拒绝
bc.READERS["dareu_jm"] = lambda c, p: (200, {})
ok = bc.refresh_device(st, cfg)
print("返回200 ->", "ok=", ok, "value=", st.value, "reason=", st.reason)
assert ok is False and st.value == 88

# 4) 正常值 77 —— 更新并消除 stale
bc.READERS["dareu_jm"] = lambda c, p: (77, {"status": 1})
ok = bc.refresh_device(st, cfg)
print("返回77  ->", "ok=", ok, "value=", st.value, "stale=", st.stale)
assert ok is True and st.value == 77 and not st.stale

bc.READERS["dareu_jm"] = orig

# 5) 缓存文件损坏时不崩溃
bad = bc.load_json(bc.CACHE_PATH + ".notexist", {})
print("缺失缓存读取 ->", bad, "(预期 {})")
assert bad == {}

print("\n全部断言通过：0 / 超时 / 越界均不会覆盖有效值，UI 不会显示 0%")
