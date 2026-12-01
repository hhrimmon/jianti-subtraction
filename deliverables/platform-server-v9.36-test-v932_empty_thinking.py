# -*- coding: utf-8 -*-
"""v9.32 探针：模型回的结果没有解题思路时，必须判失败回 423，不许把空壳当结果。

9080 id=2534 浩爷定：thinking/answer 为空或判题没回来＝一次失败，端侧按 v2.0 弹 423。
覆盖：
1. 所有题 thinking 全空 → status=failed、error.code=judge_failed、code_num=423、有 solve_failed 记录
2. 只要有一题有 thinking → 正常 done（不误杀）
3. 424 文案已按 2528 改成 9 字「大模型超时请重试」
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

os.environ["JIANTI_DATA_DIR"] = tempfile.mkdtemp(prefix="v932-empty-")

import gateway  # noqa: E402
import judge  # noqa: E402
import server_config as sc  # noqa: E402
from models import new_job  # noqa: E402
from store import Store  # noqa: E402

fails = []


def ck(name, cond, extra=""):
    if not cond:
        fails.append(name)
        print("FAIL", name, extra)
    else:
        print("ok  ", name)


def run_case(job_id, results):
    gateway.store = Store()
    job = new_job(job_id, "2040059832773436", "12345678", 100, "jt-lite-2.0")
    job["stages"]["uploading"] = "done"
    job["stages"]["gateway"] = "done"
    job["stage"] = "model"
    job["stages"]["model"] = "processing"
    gateway.store.data["jobs"][job_id] = job

    orig = judge.judge_image
    judge.judge_image = lambda image, model_id: {"results": results, "raw_text": "{}"}
    try:
        gateway._run_judge(job_id, b"\xff\xd8\xff\xe0" + b"\x00" * 100)
    finally:
        judge.judge_image = orig
    return gateway.store.data["jobs"][job_id], gateway.store.data["records"]


# 1) thinking 全空 → 423
j, recs = run_case("job-probe-empty", [
    {"answered": False, "correct": False, "thinking": "", "answer": ""},
    {"answered": False, "correct": False, "thinking": "   ", "answer": ""},
])
err = j.get("error") or {}
print("case1 status=%s error=%s" % (j.get("status"), err))
ck("全空 → failed", j.get("status") == "failed", j.get("status"))
ck("全空 → judge_failed", err.get("code") == "judge_failed", str(err))
ck("全空 → code_num 423", err.get("code_num") == 423, str(err))
ck("全空 → display 判题失败", err.get("display") == "判题失败，请重试", str(err))
ck("全空 → failure_reason", j.get("failure_reason") == "judge_failed", str(j.get("failure_reason")))
ck("全空 → 不产出 questions", not j.get("questions"), str(j.get("questions")))
sf = [r for r in recs if r.get("kind") == "solve_failed"]
ck("全空 → solve_failed 记录", bool(sf) and sf[-1]["detail"].get("error") == "judge_failed",
   str(sf[-1]["detail"] if sf else None))

# 2) 有思路 → 正常 done
j2, _ = run_case("job-probe-ok", [
    {"answered": False, "correct": False, "thinking": "", "answer": ""},
    {"answered": True, "correct": True, "thinking": "两边同时减 3", "answer": "x=2"},
])
ck("有一题有思路 → done", j2.get("status") == "done", j2.get("status"))
ck("有一题有思路 → 两题都在", len(j2.get("questions") or []) == 2,
   str(len(j2.get("questions") or [])))

# 3) 424 文案
ck("424 文案 9 字", sc.v2_message(424) == "大模型超时请重试", sc.v2_message(424))
ck("424 ≤10 字", len(sc.v2_message(424)) <= 10, str(len(sc.v2_message(424))))

print("FAILS", len(fails))
sys.exit(1 if fails else 0)
