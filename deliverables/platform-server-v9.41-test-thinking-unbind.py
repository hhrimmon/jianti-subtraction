#!/usr/bin/env python3
"""v9.40 探针：thinking 确定性脱敏 + terminal_not_found 幂等化砍除。
按 ABB 3431 审定：中间值保留、只砍最终答案句、收尾『既得解』；解绑幂等。
用法：python3 tests/probe_v940_thinking_unbind.py；退出码 0=通过，1=失败。
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

DATA_DIR = tempfile.mkdtemp(prefix="v940-probe-")
os.environ["JIANTI_DATA_DIR"] = DATA_DIR

import binding  # noqa: E402
import judge  # noqa: E402
from store import Store  # noqa: E402

fails = []


def ck(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)
    else:
        print("ok:", msg)


# ---- 1. sanitize_thinking：历史泄露样例（b99 q05/q08/q11/q19）----
cases = [
    ("先把 24 平均分成 6 份，24÷6=4，所以结果是4。", "24÷6=4"),
    ("移项得 3x=9，再两边除以3，解得x=3。", "x=3"),
    ("被除数除以除数，商为5，余为0。", "商为5"),
    ("分子分母同除以4，4/4=1，故答案是1。", "答案是1"),
    ("逐步化简得到最终结果，最终答案为 24。", "最终答案为 24"),
]
for text, leak in cases:
    clean, hit, n = judge.sanitize_thinking(text)
    ck(hit and leak not in clean, f"泄露清除：{leak!r} → {clean!r}")

# ---- 2. 中间值必须保留（ABB 3431 硬约束）----
mid = "移项得 4x=2，两边同除以4，接着算出 x 的值即可。"
clean, hit, n = judge.sanitize_thinking(mid)
ck("4x=2" in clean, f"中间值 4x=2 保留：{clean!r}")
ck("算出 x 的值" in clean, f"分步方法保留：{clean!r}")

# ---- 3. sanitize_results_thinking：就地净化 results，不动 answer ----
results = [{"answered": True, "correct": True,
            "thinking": "通分后相加，解得x=3。", "answer": "正确步骤\n解得3"}]
changed = judge.sanitize_results_thinking(results)
ck(changed == 1 and "x=3" not in results[0]["thinking"], "results thinking 净化")
ck(results[0]["answer"] == "正确步骤\n解得3", "answer 字段不被脱敏改动")

# ---- 4. 脱敏收尾文案对齐浩爷定稿 ----
clean, hit, n = judge.sanitize_thinking("一步步化简 24÷6=4")
ck(hit and "既得解" in clean and "=4" not in clean,
   f"末尾『=数字』替换为既得解：{clean!r}")

# ---- 5. binding.unbind_terminal 幂等：不存在终端不再抛 ----
store = Store()
first = binding.unbind_terminal(store, "1040059832773436")
ck(first.get("unbound") is False and first.get("already_unbound") is True,
   f"解绑不存在终端返 already_unbound：{first}")
second = binding.unbind_terminal(store, "1040059832773436")
ck(second.get("already_unbound") is True, "重复解绑仍幂等，不抛异常")

# ---- 6. 真绑定后解绑一次成功，再解绑幂等 ----
store2 = Store()
store2.data["families"]["f1"] = {"next_terminal_no": 1}
dev = binding.bind_terminal(store2, "1040059832773436", "f1", "u1", "bind")
ck("terminal_no" in dev, "先绑定成功")
un = binding.unbind_terminal(store2, "1040059832773436")
ck(un.get("unbound") is True and un.get("already_unbound") is False,
   f"已绑定终端解绑成功：{un}")
un2 = binding.unbind_terminal(store2, "1040059832773436")
ck(un2.get("already_unbound") is True, "解绑后再解绑幂等")

print("\nRESULT:", "PASS" if not fails else f"FAIL {len(fails)}")
sys.exit(1 if fails else 0)
