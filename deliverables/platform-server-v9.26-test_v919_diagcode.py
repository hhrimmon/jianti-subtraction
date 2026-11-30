#!/usr/bin/env python3
"""探针：1622 两缺口（9080 id=1673）+ v9.20 定A（9080 id=1712）
1) 取消态 job.error={code:cancelled,code_num:499}，/solve 视图透出；
2) /health、/diagnostics 只有 dead/degraded 项带 code_num，正常 ok 项不带
   （v9.20 定A：v9.19 给正常项也带 503 被 APP 误读成模型不通）。
   异常项口径：gateway/database/sessions→500、model→421（v9.25 起用 v2.0 码）。
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(HERE)
sys.path.insert(0, BASE)

import gateway as g       # noqa: E402
import models as m        # noqa: E402
import server_config as cfg  # noqa: E402

fails = []
def ck(cond, label, got=None):
    print(("PASS " if cond else "FAIL ") + label + (f" (实际 {got!r})" if got is not None else ""))
    if not cond:
        fails.append(label)

# --- 1. 取消态 error 透出（public_job 是 _solve_view 的数据源）---
job = m.new_job("fam-x", "term-x", "img", "model-x", "job-c")
job["status"] = "cancelled"
job["cancelled"] = True
job["error"] = {"code": "cancelled", "code_num": 499, "message": "任务已取消。"}
pub = m.public_job(job, include_answer=False)
ck(pub["error"]["code"] == "cancelled", "取消 error.code=cancelled", pub["error"])
ck(pub["error"]["code_num"] == 499, "取消 error.code_num=499", pub["error"])
ck(pub["error_code_num"] == 499, "public_job.error_code_num=499", pub["error_code_num"])
ck(pub["status"] == "cancelled", "取消态 status=cancelled", pub["status"])
ck(cfg.JOB_ERROR_CODES.get("cancelled") == 499, "错误码表 cancelled=499",
   cfg.JOB_ERROR_CODES.get("cancelled"))

# --- 2. 定A：store=None → database/sessions dead 必带 500；gateway ok 不带 ---
diag = g._self_diagnostics()
checks = diag["checks"]
ck(set(("gateway", "model", "database", "sessions")).issubset(checks.keys()),
   "四项检查齐全", list(checks.keys()))
ck(checks["gateway"]["status"] == "ok" and "code_num" not in checks["gateway"],
   "gateway ok 不带 code_num", checks["gateway"])
for name in ("database", "sessions"):
    ck(checks[name]["status"] == "dead" and checks[name].get("code_num") == 500,
       f"{name} dead + code_num=500", checks[name])
# 探针进程内无 key.env，model 是 dead/degraded（非 ok），必带 421（v9.25 起用 v2.0 码）
ck(checks["model"]["status"] != "ok" and checks["model"].get("code_num") == 421,
   "model 非ok 带 code_num=421（v2.0 大模型未连接）", checks["model"])
ck(diag["snapshot"].get("code_num") == 500,
   "snapshot 跟随 dead database 带 code_num=500", diag["snapshot"])

# --- 3. 显式给 ok 的 store：ok 项全不带 code_num，snapshot 也不带 ---
class FakeStore:
    def __init__(self):
        self.data = {"users": {}, "sessions": {}, "families": {}, "jobs": {}}
        self.data_dir = tempfile.mkdtemp()
        with open(os.path.join(self.data_dir, "sessions.json"), "w", encoding="utf-8") as f:
            f.write("{}")

old_store = g.store
try:
    g.store = FakeStore()
    d3 = g._self_diagnostics()
    c3 = d3["checks"]
    for name in ("gateway", "database", "sessions"):
        ck(c3[name]["status"] == "ok" and "code_num" not in c3[name],
           f"{name} ok 不带 code_num", c3[name])
    ck("code_num" not in d3["snapshot"],
       "snapshot 跟随 ok database 不带 code_num", d3["snapshot"])
    ck(d3["healthy"] is True or c3["model"]["status"] in ("dead", "degraded"),
       "healthy 判定合逻辑", d3["healthy"])
finally:
    g.store = old_store

# 4. 版本号按 id=1582 死规矩
ck(g.VERSION == "9.7.12", "VERSION=9.7.12", g.VERSION)

print("\n===", "ALL PASS" if not fails else f"FAIL {len(fails)}: {fails}", "===")
sys.exit(1 if fails else 0)
