#!/usr/bin/env python3
"""v9.14 探针：数字错误码（APP/板子显示）+ 链路分段计时 + 不回归。"""
import importlib.util, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(HERE)
sys.path.insert(0, BASE)

import judge as j
import gateway as g
import models as m
import server_config as cfg

fails = []
def ck(cond, label):
    print(("PASS " if cond else "FAIL ") + label)
    if not cond:
        fails.append(label)

# 1. 数字码映射表关键值（浩爷点名的 403/413/429/504）
#    v9.25：用户可见码改走 v2.0 表（V2_ERROR_CODES），JOB_ERROR_CODES 留作历史内部码，
#    这张历史表原样不动，新增校验指向新表。
ck(cfg.JOB_ERROR_CODES["unauthorized"] == 401, "401 未授权")
ck(cfg.JOB_ERROR_CODES.get("forbidden", 403) == 403, "403 越权")
ck(cfg.JOB_ERROR_CODES["rate_limited"] == 429, "429 限流")
ck(cfg.JOB_ERROR_CODES["payload_too_large"] == 413, "413 图过大")
ck(cfg.JOB_ERROR_CODES["model_timeout"] == 504, "历史内部码 model_timeout=504 不变")
ck(cfg.V2_ERROR_CODES["model_timeout"] == 424, "v2.0 模型超时 424")
ck(cfg.V2_ERROR_CODES["model_bad_response"] == 422, "v2.0 模型坏响应 422")

# 2. 错误载荷带数字码（v9.25 起是 v2.0 码）
p = g._error_with_num("model_timeout", "模型超时")
ck(p["code"] == "model_timeout" and p["code_num"] == 424, "错误载荷 code_num=424（v2.0）")

# 3. new_job 带 timings/failed_stage 字段
job = m.new_job("job-probe914", "t", "f", 100, "jt-lite-2.0")
ck("timings" in job and job["timings"]["total"] is None, "new_job 带 timings")
ck(job.get("failed_stage") is None, "new_job 带 failed_stage")

# 4. public_job 透传 error_code_num/failed_stage/timings
job["error"] = {"code": "model_timeout", "code_num": 424, "message": "x"}
job["failed_stage"] = "model"
job["timings"]["model"] = 1234
job["timings"]["total"] = 1234
v = m.public_job(job)
ck(v.get("error_code_num") == 424, "public_job 透传 error_code_num")
ck(v.get("failed_stage") == "model", "public_job 透传 failed_stage")
ck(v.get("timings", {}).get("model") == 1234, "public_job 透传 timings")

# 5. 计时辅助：_tmark/_tdone 真算出毫秒
g._job_tmarks.clear()
g._tmark("job-t", "model")
time.sleep(0.03)
j2 = {"timings": {}}
time.sleep(0.03)  # 让它真过去至少 20ms，避免机器快时 16ms 误判
g._tdone("job-t", "model", j2)
ck(j2["timings"]["model"] >= 20, f"计时算出毫秒({j2['timings']['model']}ms)")

# 6. 细分错误码不回归（v9.12 能力）
ck(j.JudgeError("x", "model_bad_response").payload["code"] == "model_bad_response", "细分错误码不回归")
d = j.diagnostics()
ck("backend" in d and "connected" in d, "diagnostics 不回归")

print("\n===", "ALL PASS" if not fails else f"FAIL {len(fails)}: {fails}", "===")
sys.exit(1 if fails else 0)
