# -*- coding: utf-8 -*-
"""v9.30 探针：模型接口多路自动切换（JUDGE_API_URLS）。

覆盖：
1. 没配多路时 _api_urls() 退回单路
2. 配了多路时按顺序返回、去空白
3. 第一条挂、第二条通 → 判题成功，且两条都被试过
4. 全挂 → 抛第一条的错误码（不吞成别的码）
5. 多路里的 429 也会换下一条（限流不等于全死）
"""
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.stdout.reconfigure(encoding="utf-8")

import judge  # noqa: E402

fails = []


def ck(name, cond, extra=""):
    if not cond:
        fails.append("%s %s" % (name, extra))
        print("FAIL", name, extra)
    else:
        print("ok  ", name)


GOOD = '{"results": [{"answered": true, "correct": true, "thinking": "3加4", "answer": "3 + 4 = 7"}]}'

# 1) 单路回退
judge.JUDGE_API_URLS_RAW = ""
ck("单路回退", judge._api_urls() == [judge.JUDGE_API_URL], str(judge._api_urls()))

# 2) 多路解析
judge.JUDGE_API_URLS_RAW = " http://a/v1 , http://b/v1 ,, "
ck("多路解析", judge._api_urls() == ["http://a/v1", "http://b/v1"], str(judge._api_urls()))

calls = []


def fake_post(url, body, key, timeout):
    calls.append(url)
    if url == "http://bad/v1":
        raise judge.JudgeError("模型服务连接失败（refused）", "model_unavailable")
    if url == "http://limit/v1":
        raise judge.JudgeError("大模型限流", "rate_limited")
    return {"choices": [{"message": {"content": GOOD}}]}


judge._openai_post = fake_post
judge.BACKEND = "openai"
judge.qwen_api_key = lambda: "sk-test"

# 3) 第一条挂、第二条通
judge.JUDGE_API_URLS_RAW = "http://bad/v1,http://good/v1"
calls[:] = []
res = judge.judge_image(b"\xff\xd8\xff" + b"0" * 64)
ck("挂一条换下一条", res["results"] and res["results"][0]["correct"] is True)
ck("两条都试过", calls == ["http://bad/v1", "http://good/v1"], str(calls))

# 4) 全挂 → 第一条错误码
judge.JUDGE_API_URLS_RAW = "http://bad/v1,http://bad2/v1"


def fake_post_all_bad(url, body, key, timeout):
    calls.append(url)
    raise judge.JudgeError("模型服务连接失败（refused）", "model_unavailable")


judge._openai_post = fake_post_all_bad
calls[:] = []
try:
    judge.judge_image(b"\xff\xd8\xff" + b"0" * 64)
    ck("全挂要抛错", False, "没抛")
except judge.JudgeError as e:
    ck("全挂抛 model_unavailable", e.payload.get("code") == "model_unavailable",
       str(e.payload))

# 5) 限流也换下一条
judge._openai_post = fake_post
judge.JUDGE_API_URLS_RAW = "http://limit/v1,http://good/v1"
calls[:] = []
res = judge.judge_image(b"\xff\xd8\xff" + b"0" * 64)
ck("限流换下一条", res["results"][0]["answered"] is True, str(calls))
ck("限流也走过两条", len(calls) == 2, str(calls))

# 6) diagnostics 带 api_urls
judge.JUDGE_API_URLS_RAW = "http://a/v1,http://b/v1"
d = judge.diagnostics()
ck("diagnostics 有 api_urls", d.get("api_urls") == ["http://a/v1", "http://b/v1"],
   str(d.get("api_urls")))

print("FAILS", len(fails))
sys.exit(1 if fails else 0)
