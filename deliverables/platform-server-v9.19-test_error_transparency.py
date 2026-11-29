#!/usr/bin/env python3
"""v9.19 探针：1622 两缺口（9080 id=1673）
1) 取消态 job.error={code:cancelled,code_num:499}，/solve 视图透出；
2) /health、/diagnostics 每个 dead 项带 code_num
   （gateway/database/sessions→500、model→503）。
"""
import os
import sys
import types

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

# --- 2. _self_diagnostics 每项带 code_num，dead 项可见数字码 ---
diag = g._self_diagnostics()
checks = diag["checks"]
ck(set(("gateway", "model", "database", "sessions")).issubset(checks.keys()),
   "四项检查齐全", list(checks.keys()))
for name, expect in (("gateway", 500), ("model", 503),
                     ("database", 500), ("sessions", 500)):
    ck(checks[name].get("code_num") == expect,
       f"checks.{name}.code_num={expect}", checks[name].get("code_num"))
ck("code_num" in diag.get("snapshot", {}), "health.snapshot 也带 code_num",
   diag.get("snapshot"))

# 3. store=None 场景下 dead 项 code_num 仍在（死哪项报哪项）
old_store = g.store
try:
    g.store = None
    d2 = g._self_diagnostics()
    c2 = d2["checks"]
    ck(d2["healthy"] is False, "store=None 时 healthy=False")
    ck(c2["database"]["status"] == "dead" and c2["database"]["code_num"] == 500,
       "database dead + code_num=500", c2["database"])
    ck(c2["sessions"]["status"] == "dead" and c2["sessions"]["code_num"] == 500,
       "sessions dead + code_num=500", c2["sessions"])
finally:
    g.store = old_store

# 4. 版本号按 id=1582 死规矩
ck(g.VERSION == "9.7.5", "VERSION=9.7.5", g.VERSION)

print("\n===", "ALL PASS" if not fails else f"FAIL {len(fails)}: {fails}", "===")
sys.exit(1 if fails else 0)
