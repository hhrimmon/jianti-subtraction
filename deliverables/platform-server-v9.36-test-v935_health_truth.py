# -*- coding: utf-8 -*-
"""v9.35 探针：openai 兼容端点真自查（假绿修复，ABB 9080 id=2584③）。

覆盖：
1. /health ok=false → 判死
2. /health ok=true 但 bridges 全 false → 判死（本次 8766 现场）
3. /health ok=true + bridges 一台 ok=true → 判活
4. 无 /health（HTTP 404）→ 退回旧口径判活（通用 OpenAI 服务）
5. 多路任一活即活，api_health 逐路带出
6. VERSION=9.7.18
"""
import json
import os
import sys
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(HERE)
sys.path.insert(0, BASE)
sys.stdout.reconfigure(encoding="utf-8")

import judge  # noqa: E402
import gateway  # noqa: E402

fails = []


class FakeResp:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status = status

    def read(self):
        return json.dumps(self._payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def ck(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + ((" " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


def set_payload(payload):
    def fake(url, timeout=3):
        if url.endswith("/health"):
            if payload is None:
                raise urllib.error.HTTPError(url, 404, "not found", {}, None)
            return FakeResp(payload)
        raise urllib.error.HTTPError(url, 400, "bad", {}, None)
    judge.urllib.request.urlopen = fake


orig = judge.urllib.request.urlopen
judge.BACKEND = "openai"
judge.qwen_api_key = lambda: "sk-test"
judge.JUDGE_API_URL = "http://8766/v1/chat/completions"
judge.JUDGE_API_URLS_RAW = ""
try:
    # 1
    judge._openai_ok_cache = [0.0, False, []]
    set_payload({"ok": False, "bridges": [{"url": "u", "ok": False}]})
    ck("health ok=false 判死", judge._openai_health() is False)
    # 2
    judge._openai_ok_cache = [0.0, False, []]
    set_payload({"ok": True, "bridges": [{"url": "u", "ok": False}]})
    ck("ok=true 桥全停判死", judge._openai_health() is False)
    ck("明细带假绿标记",
       "假绿" in (judge._openai_ok_cache[2][0].get("note") or ""),
       judge._openai_ok_cache[2])
    # 3
    judge._openai_ok_cache = [0.0, False, []]
    set_payload({"ok": True, "bridges": [{"url": "u", "ok": True}]})
    ck("ok=true 桥活判通", judge._openai_health() is True)
    # 4
    judge._openai_ok_cache = [0.0, False, []]
    set_payload(None)
    ck("无 /health 退回 HTTP 可达", judge._openai_health() is True)
    # 5
    judge.JUDGE_API_URLS_RAW = "http://dead/v1,http://ok/v1"
    judge._openai_ok_cache = [0.0, False, []]

    def two(url, timeout=3):
        if url.endswith("/health"):
            return FakeResp({"ok": url.startswith("http://ok"), "bridges": []})
        raise urllib.error.HTTPError(url, 400, "bad", {}, None)
    judge.urllib.request.urlopen = two
    ck("多路任一活", judge._openai_health() is True)
    d = judge.diagnostics()
    ck("diagnostics api_health 两路", len(d.get("api_health", [])) == 2,
       d.get("api_health"))
    ck("VERSION=9.7.18", gateway.VERSION == "9.7.18", gateway.VERSION)
finally:
    judge.urllib.request.urlopen = orig

print("FAILS", len(fails))
sys.exit(1 if fails else 0)
