#!/usr/bin/env python3
"""v9.18 探针：思路按长度截断分段 thinking_segments（9080 id=1640/1655）。

- 切分函数 split_thinking_segments 纯数据在 models.py；
- 阈值常量 THINKING_SEGMENT_MAX_CHARS 在 server_config.py（参数化，口径变改一行）；
- gateway _solve_view / cards _job_view 的 questions[] 新增 thinking_segments，
  原 thinking 原样保留，老客户端不受影响。
"""
import os, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(HERE)
sys.path.insert(0, BASE)

import models as m
import cards as c
import gateway as g
import server_config as cfg
from store import Store

fails = []
def ck(cond, label):
    print(("PASS " if cond else "FAIL ") + label)
    if not cond:
        fails.append(label)

LIM = cfg.THINKING_SEGMENT_MAX_CHARS

# 1. 阈值参数化存在且合理
ck(isinstance(LIM, int) and LIM == 200,
   f"THINKING_SEGMENT_MAX_CHARS=200 (实际 {LIM})")

# 2. 空值/噪声
ck(m.split_thinking_segments(None) == [], "None -> []")
ck(m.split_thinking_segments("") == [], "空串 -> []")
ck(m.split_thinking_segments("   ") == [], "纯空白 -> []")
ck(m.split_thinking_segments("  \u00a0\u200b\ufeff  ") == [], "NBSP/零宽/BOM -> []")

# 3. 短文本单段、原样（含噪声清洗）
one = m.split_thinking_segments("第一步 3+4=7", LIM)
ck(len(one) == 1 and "3+4=7" in one[0], "短文本单段")
noisy = m.split_thinking_segments("3\u00a0+\u00a04=7", LIM)
ck("\u00a0" not in noisy[0] and "3 + 4=7" == noisy[0],
   "NBSP 清洗成普通空格")

# 4. 单行超长按阈值硬切，每段不超阈值
long_line = "数" * (LIM * 2 + 13)
segs = m.split_thinking_segments(long_line, LIM)
ck(len(segs) == 3, f"行长{LIM*2+13} -> 3段 (实际 {len(segs)})")
ck(all(len(s) <= LIM for s in segs), "每段不超过阈值")
ck("".join(segs) == long_line, "硬切不丢字")

# 5. 多行：短行合并、空行分段、超阈值另起段
txt = "第一步：设x\n第二步：列式\n\n第三步：解得7"
ml = m.split_thinking_segments(txt, LIM)
ck(len(ml) == 2, f"空行分段 -> 2段 (实际 {len(ml)})")
ck("第一步" in ml[0] and "第二步" in ml[0], "前两行合并为一段")
ck("第三步" in ml[1], "空行后另起一段")

# 6. 真实长样本（234 字单行，43 job-6517a4107f32 形态）切分不超阈值
long_real = "师傅徒弟检修应用题" * 26  # >234 字单行
r = m.split_thinking_segments(long_real, LIM)
ck(len(r) >= 2 and all(len(s) <= LIM for s in r),
   "真实长单行样本切分合规")

# 7. gateway /solve 轮询视图 questions[] 透出 thinking_segments，原 thinking 不动
tmp = tempfile.mkdtemp(prefix="v918-")
st = Store(data_dir=tmp)
st.data["families"]["f-test"] = {"family_id": "f-test", "daily_cards": 10,
                                  "advance_ratio": 0}
job = m.new_job("job-v918", "t-dev", "f-test", 100, "jt-lite-2.0")
long_think = "甲" * (LIM + 30)
job["questions"] = [
    {"index": 0, "question_id": "job-v918-q1", "answer_status": "answered",
     "correct": True, "thinking": long_think, "answer": "3+4=7", "unlocked": True},
    {"index": 1, "question_id": "job-v918-q2", "answer_status": "unanswered",
     "correct": None, "thinking": "短思路", "answer": "", "unlocked": False},
]
st.data["jobs"]["job-v918"] = job
st.save()

class Fake:
    pass
v = g.Handler._solve_view(Fake(), job)
q0 = v["questions"][0]
ck(q0.get("thinking") == long_think, "轮询视图原 thinking 原样保留")
ck(len(q0.get("thinking_segments", [])) == 2, "长思路切 2 段")
ck(all(len(s) <= LIM for s in q0["thinking_segments"]), "分段各不超阈值")
q1 = v["questions"][1]
ck(q1.get("thinking_segments") == ["短思路"], "短思路单段")

# 8. 扣卡视图 _job_view 也带 thinking_segments
out = c.deduct_card(st, "f-test", job_id="job-v918", question_index=0)
jv = out.get("job") or {}
ck(len(jv.get("questions", [{}])[0].get("thinking_segments", [])) == 2,
   "扣卡视图长思路切 2 段")
ck(jv.get("questions", [{}])[1].get("thinking_segments") == ["短思路"],
   "扣卡视图短思路单段")

# 9. 版本号 9.7.10
ck(g.VERSION == "9.7.11", f"VERSION=9.7.11 (实际 {g.VERSION})")

print("\n===", "ALL PASS" if not fails else f"FAIL {len(fails)}: {fails}", "===")
sys.exit(1 if fails else 0)
