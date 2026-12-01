#!/usr/bin/env python3
"""探针：9080 1786/1787 —— 503 真因修复。

旧 bug：gateway._run_judge 把所有 model 段异常的 failure_reason 一律写成
"model_unavailable"，APP errInfo 先判 failure_reason 再判 code_num，
导致 model_timeout(504)/model_bad_response(502)/model_http_error(502)
全被误报成 503「模型服务未通」。

修复：failure_reason 传真实错误码（p["code"]），APP 才能映射到正确文案。

进程内跑：桩 judge.judge_image 抛各类 JudgeError，直接调 gateway._run_judge，
断言 job.failure_reason == 真实 code 且 error.code_num 对齐。退出码 0=通过。
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

os.environ["JIANTI_DATA_DIR"] = tempfile.mkdtemp(prefix="v921-failreason-")

import gateway as g       # noqa: E402
import judge              # noqa: E402
import server_config as cfg  # noqa: E402
from models import new_job  # noqa: E402
from store import Store   # noqa: E402

fails = []
def ck(cond, label, got=None):
    print(("PASS " if cond else "FAIL ") + label + (f" (实际 {got!r})" if got is not None else ""))
    if not cond:
        fails.append(label)

g.store = Store()

# 每类 model 异常：期望 failure_reason = 真实 code，code_num 对齐错误码表
CASES = [
    ("model_timeout", judge.JudgeError("模型服务超时", "model_timeout"), 424),
    ("model_bad_response", judge.JudgeError("模型返回无法解析", "model_bad_response"), 422),
    ("model_http_error", judge.JudgeError("模型服务返回 HTTP 500", "model_http_error"), 422),
    ("model_not_connected", judge.ModelNotConnectedError(), 421),
    ("judge_failed", judge.JudgeError("判题失败", "judge_failed"), 423),
]

orig = judge.judge_image
try:
    for i, (code, exc, want_num) in enumerate(CASES):
        job_id = f"job-probe-v921-{i}"
        job = new_job(job_id, "term-x", "fam-x", 100, "jt-lite-2.0")
        for st in ("uploading", "gateway"):
            job["stages"][st] = "done"
        job["stage"] = "model"
        job["stages"]["model"] = "processing"
        g.store.data["jobs"][job_id] = job

        def raiser(image, model_id, _e=exc):
            raise _e
        judge.judge_image = raiser
        g._run_judge(job_id, b"\xff\xd8\xff\xe0" + b"\x00" * 100)

        job = g.store.data["jobs"][job_id]
        ck(job["status"] == "failed", f"{code}: status=failed", job["status"])
        ck(job.get("failure_reason") == code,
           f"{code}: failure_reason=真实码(不再一律model_unavailable)",
           job.get("failure_reason"))
        ck((job.get("error") or {}).get("code") == code,
           f"{code}: error.code", (job.get("error") or {}).get("code"))
        ck((job.get("error") or {}).get("code_num") == want_num,
           f"{code}: error.code_num={want_num}", (job.get("error") or {}).get("code_num"))
        ck(job.get("failed_stage") == "model",
           f"{code}: failed_stage=model", job.get("failed_stage"))
finally:
    judge.judge_image = orig

ck(g.VERSION == "9.7.15", "VERSION=9.7.15", g.VERSION)

print("\n===", "ALL PASS" if not fails else f"FAIL {len(fails)}: {fails}", "===")
sys.exit(1 if fails else 0)
