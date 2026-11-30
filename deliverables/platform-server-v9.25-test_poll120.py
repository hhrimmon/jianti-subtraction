#!/usr/bin/env python3
"""v9.15 探针：轮询/模型/僵尸超时 60→120 对齐（浩爷 2026-11-29 令，id=1593）
+ 版本号死规矩（id=1582：gateway.py VERSION 唯一版本号，逐版往上走）。"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(HERE)
sys.path.insert(0, BASE)

# 探针进程内不加载 key.env：显式清掉 env 覆盖，验证默认值就是 120
os.environ.pop("JUDGE_TIMEOUT_SECONDS", None)

import gateway as g       # noqa: E402
import judge as j         # noqa: E402
import models as m        # noqa: E402
import server_config as cfg  # noqa: E402

fails = []
def ck(cond, label):
    print(("PASS " if cond else "FAIL ") + label)
    if not cond:
        fails.append(label)

# 1. 客户端轮询超时 120 秒，码仍 50401
ck(cfg.POLL_TIMEOUT_SECONDS == 120, f"POLL_TIMEOUT_SECONDS=120 (实际 {cfg.POLL_TIMEOUT_SECONDS})")
ck(cfg.POLL_TIMEOUT_CODE == "50401", f"POLL_TIMEOUT_CODE=50401 (实际 {cfg.POLL_TIMEOUT_CODE})")
ck(cfg.POLL_INTERVAL_SECONDS == 1, "轮询间隔 1 秒不变")

# 2. 模型超时默认对齐 120（env 未覆盖时）
ck(j.JUDGE_TIMEOUT == 120, f"JUDGE_TIMEOUT 默认=120 (实际 {j.JUDGE_TIMEOUT})")

# 3. 僵尸 job 阈值 = 2×轮询 = 240 秒
ck(g.STALE_JOB_MAX_AGE_SECONDS == 240,
   f"STALE_JOB_MAX_AGE_SECONDS=240 (实际 {g.STALE_JOB_MAX_AGE_SECONDS})")

# 4. 版本号按 id=1582 规矩往上走一位
ck(g.VERSION == "9.7.11", f"VERSION=9.7.11 (实际 {g.VERSION})")

# 5. gateway 导入的轮询常量一致（_solve_view 据此拼 poll 提示回 APP/板子）
ck(g.POLL_TIMEOUT_SECONDS == cfg.POLL_TIMEOUT_SECONDS == 120,
   f"gateway poll 提示 timeout_seconds=120 (实际 {g.POLL_TIMEOUT_SECONDS})")
ck(g.POLL_TIMEOUT_CODE == cfg.POLL_TIMEOUT_CODE == "50401",
   "gateway poll 提示 timeout_code=50401")
ck(g.POLL_INTERVAL_SECONDS == 1, "gateway poll 提示 interval_seconds=1")

print("\n===", "ALL PASS" if not fails else f"FAIL {len(fails)}: {fails}", "===")
sys.exit(1 if fails else 0)
