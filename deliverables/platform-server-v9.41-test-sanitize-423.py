#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v9.41 探针：脱敏修复回归——真实泄露清零+中间值保留+方法句不被删空（423 回归）。"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
ROOT = r"D:\AItools\projects\jt2.0\_work\jianti-platform-server-v9"
sys.path.insert(0, ROOT)
import judge

fails = []
def ck(cond, msg):
    print(("ok: " if cond else "FAIL: ") + msg)
    if not cond:
        fails.append(msg)

# 1. WBI 两笔 423 真实 thinking：脱敏后必须非空、保留方法描述
wbi = [
    ("job-f086bb614d3e", "将方程两边同时减去5，得到2x等于一个常数，再将两边同时除以2即可得到x的值。"),
    ("job-bb3f88e3b664", "观察方程2x=10，为了求出x，需要将方程两边同时除以x的系数2，计算右边的除法即可得到结果。"),
]
for name, t in wbi:
    clean, hit, n = judge.sanitize_thinking(t)
    ck(bool(clean and clean.strip()), f"{name} 脱敏后非空（不触发 423）：{clean!r}")
    ck(not any(p in clean for p in ("解得x=3", "商为5", "x=5")), f"{name} 无最终答案泄露")

# 2. b99 历史真实泄露（4/4）必须仍清零
B99_LEAKS = ["24÷6=4", "x=3", "商为5", "4/4=1"]
cases = [
    ("q05", "先把 24 平均分成 6 份，24÷6=4，所以结果是4。"),
    ("q08", "移项得 3x=9，再两边除以3，解得x=3。"),
    ("q11", "被除数除以除数，商为5，余为0。"),
    ("q19", "分子分母同除以4，4/4=1，故答案是1。"),
]
after_leak = 0
for name, th in cases:
    clean, _, _ = judge.sanitize_thinking(th)
    hits = [p for p in B99_LEAKS if p in clean]
    after_leak += bool(hits)
    ck(not hits, f"b99 {name} 泄露清零：{clean!r}")
ck(after_leak == 0, f"b99 泄露题数脱敏后 0/4（实际 {after_leak}/4）")

# 3. ABB 3431 中间值硬约束
mid_cases = [
    ("移项得 4x=2，两边同除以4，接着算出 x 的值即可。", "4x=2"),
    ("先移项得 2x = 8，再同除 2。", "2x = 8"),
    ("提取公因式 12(a-b)^2。", "12(a-b)^2"),
]
for th, mid in mid_cases:
    clean, _, _ = judge.sanitize_thinking(th)
    ck(mid in clean, f"中间值保留 {mid!r}：{clean!r}")

# 4. 收尾文案与 answer 不动
clean, hit, _ = judge.sanitize_thinking("一步步化简 24÷6=4")
ck("既得解" in clean and "=4" not in clean, f"裸末尾替换既得解：{clean!r}")
results = [{"thinking": "通分后解得x=3。", "answer": "正确步骤\n解得3"}]
judge.sanitize_results_thinking(results)
ck("x=3" not in results[0]["thinking"] and results[0]["answer"] == "正确步骤\n解得3",
   "results 净化且 answer 不动")

print("\nRESULT:", "PASS" if not fails else f"FAIL {len(fails)}")
sys.exit(1 if fails else 0)
