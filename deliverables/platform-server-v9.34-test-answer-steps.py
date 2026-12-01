# -*- coding: utf-8 -*-
"""v9.33 探针（9080 id=2558）：答案步骤逐行——服务端后处理兜底。

规则：answer 里的 `=>` 与箭头分隔一律换成换行；已含换行的原样保留；
thinking 不动（那不是「答案步骤」）。
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

os.environ["JIANTI_DATA_DIR"] = tempfile.mkdtemp(prefix="v933-steps-")

import gateway  # noqa: E402
from models import new_job  # noqa: E402
from store import Store  # noqa: E402

fails = []


def ck(name, cond, extra=""):
    if not cond:
        fails.append(name)
        print("FAIL", name, extra)
    else:
        print("ok  ", name)


# 1) 纯函数：三种分隔符 → 换行
fn = gateway._answer_steps
cases = [
    ("2x = 7 - 3 => 2x = 4 => x = 2", ["2x = 7 - 3", "2x = 4", "x = 2"]),
    ("3x + 2 = 11 → 3x = 9 → x = 3", ["3x + 2 = 11", "3x = 9", "x = 3"]),
    ("3x + 2 = 11 ➜ 3x = 9", ["3x + 2 = 11", "3x = 9"]),
    ("24 ÷ 6 = 4", ["24 ÷ 6 = 4"]),
    ("3x = 9\n3x / 3 = 9 / 3\nx = 3", ["3x = 9", "3x / 3 = 9 / 3", "x = 3"]),
]
for raw, want in cases:
    got = [ln for ln in fn(raw).splitlines() if ln.strip()]
    ck("分隔符 %r" % raw[:20], got == want, str(got))

# 2) 端到端：结果写进 job 时 answer 已换行
gateway.store = Store()
job_id = "job-probe-steps"
job = new_job(job_id, "2040059832773436", "12345678", 100, "jt-lite-2.0")
job["stages"]["uploading"] = "done"
job["stages"]["gateway"] = "done"
job["stage"] = "model"
job["stages"]["model"] = "processing"
gateway.store.data["jobs"][job_id] = job

import judge  # noqa: E402
orig = judge.judge_image
judge.judge_image = lambda image, model_id: {"results": [{
    "answered": True, "correct": True,
    "thinking": "两边同时减 3，再除以 2。",
    "answer": "2x = 7 - 3 => 2x = 4 => x = 2"}], "raw_text": "{}"}
try:
    gateway._run_judge(job_id, b"\xff\xd8\xff\xe0" + b"\x00" * 100)
finally:
    judge.judge_image = orig

j = gateway.store.data["jobs"][job_id]
ans = j["questions"][0]["answer"]
print("落盘 answer =", repr(ans))
ck("端到端 done", j["status"] == "done")
ck("端到端三行", len([ln for ln in ans.splitlines() if ln.strip()]) == 3)
ck("端到端无 =>", "=>" not in ans and "→" not in ans)
ck("顶部 answer 已兜底", "=>" not in (j.get("answer") or ""))
ck("thinking 未被改", j["questions"][0]["thinking"] == "两边同时减 3，再除以 2。")

print("FAILS", len(fails))
sys.exit(1 if fails else 0)
