#!/usr/bin/env python3
"""v9.17 探针：job 视图 questions[].has_answer + 没答案不扣卡（浩爷 2026-11-29）。"""
import importlib.util, os, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(HERE)
sys.path.insert(0, BASE)

import models as m
import cards as c
import gateway as g
from store import Store

fails = []
def ck(cond, label):
    print(("PASS " if cond else "FAIL ") + label)
    if not cond:
        fails.append(label)

# 1. 判定语义：按 answer 内容，不看 answer_status
ck(m.question_has_answer({"answer": "3+4=7"}) is True, "有答案字符串 True")
ck(m.question_has_answer({"answer": "   "}) is False, "空白答案 False")
ck(m.question_has_answer({"answer": None}) is False, "None 答案 False")
ck(m.question_has_answer({"answer": "", "answer_status": "answered"}) is False,
   "answered 但空串 False（按内容不按状态）")
ck(m.question_has_answer({"answer": "x", "answer_status": "unanswered"}) is True,
   "unanswered 但有内容 True（按内容不按状态）")
ck(m.question_has_answer(None) is False, "非 dict False")

# 2. 构造临时 store：一个家庭，一个 job 两题（一题有答案一题没答案）
tmp = tempfile.mkdtemp(prefix="v917-")
st = Store(data_dir=tmp)
st.data["families"]["f-test"] = {"family_id": "f-test", "daily_cards": 10,
                                  "advance_ratio": 0}
job = m.new_job("job-v917", "t-dev", "f-test", 100, "jt-lite-2.0")
job["questions"] = [
    {"index": 0, "question_id": "job-v917-q1", "answer_status": "answered",
     "correct": True, "thinking": "思路1", "answer": "3+4=7", "unlocked": False},
    {"index": 1, "question_id": "job-v917-q2", "answer_status": "unanswered",
     "correct": None, "thinking": "思路2", "answer": "", "unlocked": False},
]
st.data["jobs"]["job-v917"] = job
st.save()

# 3. 轮询视图透出 has_answer
view = g.Handler._solve_view(None, job) if False else None  # 走实例方法不方便；直接构造
# _solve_view 是实例方法，用 unbound 调用（只用到 self._send 之外的字段，此处不调）
class Fake:
    pass
fake = Fake()
v = g.Handler._solve_view(fake, job)
ck(len(v["questions"]) == 2, "轮询视图两题")
ck(v["questions"][0].get("has_answer") is True, "轮询视图题1 has_answer=True")
ck(v["questions"][1].get("has_answer") is False, "轮询视图题2 has_answer=False")

# 4. 有答案题扣卡成功、余额-1
out = c.deduct_card(st, "f-test", job_id="job-v917", question_index=0)
ck(out.get("deducted") is True and out.get("has_answer") is True,
   "有答案题扣卡成功+has_answer=True")
bal_after_first = c.check_cards(st, "f-test")["balance"]
ck(bal_after_first == 9, "有答案题扣1张余额9")

# 5. 没答案题扣卡不扣、不解锁、不记流水
before_records = len(st.data["records"])
out2 = c.deduct_card(st, "f-test", job_id="job-v917", question_index=1)
ck(out2.get("deducted") is False and out2.get("no_answer") is True,
   "没答案题不扣卡+no_answer=True")
ck(c.check_cards(st, "f-test")["balance"] == bal_after_first,
   "没答案题余额不变")
ck(job["questions"][1].get("unlocked", False) is False, "没答案题未解锁")
ck(len(st.data["records"]) == before_records, "没答案题不记流水")

# 6. 查卡接口 can_deduct：没答案题 False
chk = c.check_cards(st, "f-test", question_id="job-v917-q2")
ck(chk.get("has_answer") is False and chk.get("can_deduct") is False,
   "查卡没答案题 can_deduct=False")
chk1 = c.check_cards(st, "f-test", question_id="job-v917-q1")
ck(chk1.get("has_answer") is True, "查卡有答案题 has_answer=True")

# 7. 扣卡视图 questions 透出 has_answer
out3 = c.deduct_card(st, "f-test", job_id="job-v917", question_index=0)  # 已解锁幂等
ck(out3.get("already_unlocked") is True, "已解锁再点不重复扣")
jv = out3.get("job") or {}
ck(jv.get("questions", [{}])[1].get("has_answer") is False,
   "扣卡视图题2 has_answer=False")

print("\n===", "ALL PASS" if not fails else f"FAIL {len(fails)}: {fails}", "===")
sys.exit(1 if fails else 0)
