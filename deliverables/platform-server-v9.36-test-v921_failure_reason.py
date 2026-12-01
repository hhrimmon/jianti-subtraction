#!/usr/bin/env python3
"""鎺㈤拡锛?080 1786/1787 鈥斺€?503 鐪熷洜淇銆?

鏃?bug锛歡ateway._run_judge 鎶婃墍鏈?model 娈靛紓甯哥殑 failure_reason 涓€寰嬪啓鎴?
"model_unavailable"锛孉PP errInfo 鍏堝垽 failure_reason 鍐嶅垽 code_num锛?
瀵艰嚧 model_timeout(504)/model_bad_response(502)/model_http_error(502)
鍏ㄨ璇姤鎴?503銆屾ā鍨嬫湇鍔℃湭閫氥€嶃€?

淇锛歠ailure_reason 浼犵湡瀹為敊璇爜锛坧["code"]锛夛紝APP 鎵嶈兘鏄犲皠鍒版纭枃妗堛€?

杩涚▼鍐呰窇锛氭々 judge.judge_image 鎶涘悇绫?JudgeError锛岀洿鎺ヨ皟 gateway._run_judge锛?
鏂█ job.failure_reason == 鐪熷疄 code 涓?error.code_num 瀵归綈銆傞€€鍑虹爜 0=閫氳繃銆?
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
    print(("PASS " if cond else "FAIL ") + label + (f" (瀹為檯 {got!r})" if got is not None else ""))
    if not cond:
        fails.append(label)

g.store = Store()

# 姣忕被 model 寮傚父锛氭湡鏈?failure_reason = 鐪熷疄 code锛宑ode_num 瀵归綈閿欒鐮佽〃
CASES = [
    ("model_timeout", judge.JudgeError("妯″瀷鏈嶅姟瓒呮椂", "model_timeout"), 424),
    ("model_bad_response", judge.JudgeError("妯″瀷杩斿洖鏃犳硶瑙ｆ瀽", "model_bad_response"), 422),
    ("model_http_error", judge.JudgeError("妯″瀷鏈嶅姟杩斿洖 HTTP 500", "model_http_error"), 422),
    ("model_not_connected", judge.ModelNotConnectedError(), 421),
    ("judge_failed", judge.JudgeError("鍒ら澶辫触", "judge_failed"), 423),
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
           f"{code}: failure_reason=鐪熷疄鐮?涓嶅啀涓€寰媘odel_unavailable)",
           job.get("failure_reason"))
        ck((job.get("error") or {}).get("code") == code,
           f"{code}: error.code", (job.get("error") or {}).get("code"))
        ck((job.get("error") or {}).get("code_num") == want_num,
           f"{code}: error.code_num={want_num}", (job.get("error") or {}).get("code_num"))
        ck(job.get("failed_stage") == "model",
           f"{code}: failed_stage=model", job.get("failed_stage"))
finally:
    judge.judge_image = orig

ck(g.VERSION == "9.7.18", "VERSION=9.7.18", g.VERSION)

print("\n===", "ALL PASS" if not fails else f"FAIL {len(fails)}: {fails}", "===")
sys.exit(1 if fails else 0)

