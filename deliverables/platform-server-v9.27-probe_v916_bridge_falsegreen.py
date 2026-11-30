#!/usr/bin/env python3
"""v9.16 探针：修 judge.diagnostics 对 browser=false 的假红。

证据（2026-11-29 43 生产实测）：qw_bridge 判题后 _reset_browser() 把
self.page 置空 → /health 报 browser=false 是懒启动空闲态；判题中 17 次
采样全 browser=false，job 照样 done（model 段 98s）。所以 browser=false
不该告警；真故障标志是 headless=true 或 desktop_reason 非空。

用法：python3 tests/probe_v916_bridge_falsegreen.py，退出码 0=通过。
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import judge  # noqa: E402


class _FakeResp:
    def __init__(self, payload):
        self._p = payload

    def read(self):
        return json.dumps(self._p).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _diag_with(payload):
    """用给定桥 /health 回包跑 judge.diagnostics()（清缓存避免粘连）。"""
    import urllib.request
    real = urllib.request.urlopen
    real_backend, real_url = judge.BACKEND, judge.BRIDGE_URL
    real_urls = list(judge.BRIDGE_URLS)
    urllib.request.urlopen = lambda url, timeout=3: _FakeResp(payload)
    judge.BACKEND, judge.BRIDGE_URL = "qw_bridge", "http://127.0.0.1:8001/solve"
    # v9.27 起 diagnostics 逐台遍历 BRIDGE_URLS（多桥并行），探针也要给一台。
    judge.BRIDGE_URLS = ["http://127.0.0.1:8001/solve"]
    judge._bridge_ok_cache[0] = 0.0
    try:
        return judge.diagnostics()
    finally:
        urllib.request.urlopen = real
        judge.BACKEND, judge.BRIDGE_URL = real_backend, real_url
        judge.BRIDGE_URLS = real_urls
        judge._bridge_ok_cache[0] = 0.0


def main():
    ok = True

    # 场景1：browser=false 空闲态（headless=false、无 reason）→ 不得告警
    idle = _diag_with({"ok": True, "browser": False, "headless": False,
                       "desktop": "hidden", "desktop_reason": None})
    print("空闲态 warning=", repr(idle.get("warning")), "connected=", idle.get("connected"))
    ok &= idle.get("connected") is True
    ok &= not idle.get("warning")  # 关键：browser=false 不再假红

    # 场景2：headless=true → 必须告警
    headless = _diag_with({"ok": True, "browser": False, "headless": True,
                           "desktop_reason": None})
    print("headless warning=", repr(headless.get("warning")))
    ok &= bool(headless.get("warning"))
    ok &= "headless" in headless.get("warning", "")

    # 场景3：desktop_reason 非空（隐藏桌面没起来）→ 必须告警
    noreason = _diag_with({"ok": True, "browser": False, "headless": False,
                           "desktop_reason": "No module named 'pyvda'"})
    print("桌面未就绪 warning=", repr(noreason.get("warning")))
    ok &= bool(noreason.get("warning"))
    ok &= "桌面" in noreason.get("warning", "")

    # 场景4：判题中 browser=true → 不得告警
    busy = _diag_with({"ok": True, "browser": True, "headless": False,
                       "desktop_reason": None})
    ok &= not busy.get("warning")

    print("PASS: v9.16 browser=false 假红已修，headless/reason 真故障仍告警" if ok
          else "FAIL: v9.16 桥假红探针未通过")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
