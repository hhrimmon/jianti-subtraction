# -*- coding: utf-8 -*-
"""v9.36 探针：上游全停时 model=degraded（网关整体健康），端点不可达才 dead。"""
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
sys.stdout.reconfigure(encoding="utf-8")
import gateway as g  # noqa: E402

fails = []


def ck(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if extra else ""))
    if not cond:
        fails.append(name)


class FakeStore:
    def __init__(self):
        self.data = {"users": {}, "sessions": {}, "families": {}, "jobs": {}}
        self.data_dir = os.path.join(os.path.dirname(BASE), "_work", "_tmp", "probe_v936_data")
        os.makedirs(self.data_dir, exist_ok=True)
        with open(os.path.join(self.data_dir, "sessions.json"), "w", encoding="utf-8") as f:
            f.write("{}")


orig_store = g.store
g.store = FakeStore()
orig = g.judge.diagnostics
try:
    g.judge.diagnostics = lambda: {
        "backend": "openai", "connected": False,
        "api_health": [{"url": "http://8766/v1/chat/completions", "ok": False,
                        "status": 200, "reported_ok": True,
                        "bridges": [{"url": "u", "ok": False}], "healthy_bridges": 0}],
        "warning": "模型端点自查失败（连不上、超时或底层桥全停）。"}
    d = g._self_diagnostics()
    ck("上游全停 model=degraded", d["checks"]["model"]["status"] == "degraded",
       d["checks"]["model"]["status"])
    ck("网关整体仍健康", d["healthy"] is True)
    ck("degraded 带 code_num=421", d["checks"]["model"].get("code_num") == 421)

    g.judge.diagnostics = lambda: {
        "backend": "openai", "connected": False,
        "api_health": [{"url": "http://8766/v1/chat/completions", "ok": False,
                        "error": "timed out"}],
        "warning": "模型端点自查失败（连不上、超时或底层桥全停）。"}
    d = g._self_diagnostics()
    ck("端点不可达 model=dead", d["checks"]["model"]["status"] == "dead")
    ck("有 dead 整体健康=false", d["healthy"] is False)
finally:
    g.judge.diagnostics = orig
    g.store = orig_store

ck("VERSION=9.7.18", g.VERSION == "9.7.18", g.VERSION)
print("FAILS", len(fails))
sys.exit(1 if fails else 0)
