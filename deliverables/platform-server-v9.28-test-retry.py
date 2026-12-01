# -*- coding: utf-8 -*-
"""v9.28 探针：judge_image 对 model_bad_response 再给一次机会。

背景（浩爷 2026-12-01）：20 笔配对里出现偶发失真（模型不看图回散文），
解析必然失败；这类失真换一次就好。要求：
- 只有 model_bad_response 重试，超时/连不上/HTTP 立刻抛；
- 两次加起来不能超过 timeout（剩余不足 40 秒就不再试）；
- 第二次成功就返回，不要因为第一次失败就把 job 判死。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import time  # noqa: E402
import judge  # noqa: E402

fails = []


def ck(name, cond, extra=""):
    if cond:
        print("  PASS %s" % name)
    else:
        print("  FAIL %s %s" % (name, extra))
        fails.append(name)


calls = []


def make_once(seq):
    """seq: 依次返回的异常或结果"""

    def _once(image_bytes, model_id, timeout):
        calls.append(timeout)
        time.sleep(0.4)  # 模拟一点点耗时，好验证第二次拿到的预算真的变小了
        item = seq.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    return _once


OK = {"results": [{"answered": False, "correct": False,
                   "thinking": "把 3 和 4 合起来得到 7。既得解", "answer": "3 + 4 = 7"}],
      "raw_text": '{"results": []}'}

print("== 1) 一次坏一次好：应重试并返回成功")
calls.clear()
judge._judge_once = make_once([judge.JudgeError("模型返回无法解析为判题结果。", "model_bad_response"), OK])
out = judge.judge_image(b"\xff\xd8\xff", timeout=180)
ck("返回第二次结果", out is OK)
ck("确实调了两次", len(calls) == 2, "calls=%d" % len(calls))
ck("第二次剩余预算 < 第一次", calls[1] < calls[0], str(calls))

print("== 2) 超时类错误不重试")
calls.clear()
judge._judge_once = make_once([judge.JudgeError("模型服务超时。", "model_timeout")])
try:
    judge.judge_image(b"\xff\xd8\xff", timeout=180)
    ck("应当抛错", False)
except judge.JudgeError as e:
    ck("抛 model_timeout", e.code == "model_timeout")
ck("只调了一次", len(calls) == 1, "calls=%d" % len(calls))

print("== 3) 预算不够就不重试（timeout=30 剩不到 40 秒）")
calls.clear()
judge._judge_once = make_once([judge.JudgeError("模型返回无法解析为判题结果。", "model_bad_response")])
try:
    judge.judge_image(b"\xff\xd8\xff", timeout=30)
    ck("应当抛错", False)
except judge.JudgeError as e:
    ck("抛 model_bad_response", e.code == "model_bad_response")
ck("只调了一次", len(calls) == 1, "calls=%d" % len(calls))

print("== 4) 第一次就成功：不重试")
calls.clear()
judge._judge_once = make_once([OK])
out = judge.judge_image(b"\xff\xd8\xff", timeout=180)
ck("返回第一次结果", out is OK)
ck("只调了一次", len(calls) == 1, "calls=%d" % len(calls))

print("== 5) 两次都坏：如实抛出，不编结果")
calls.clear()
judge._judge_once = make_once([judge.JudgeError("坏1", "model_bad_response"),
                               judge.JudgeError("坏2", "model_bad_response")])
try:
    judge.judge_image(b"\xff\xd8\xff", timeout=180)
    ck("应当抛错", False)
except judge.JudgeError as e:
    ck("抛 model_bad_response", e.code == "model_bad_response")
ck("调了两次", len(calls) == 2, "calls=%d" % len(calls))

print("== 6) JudgeError 仍带 raw_text（排障用）")
e = judge.JudgeError("坏", "model_bad_response", raw_text="未检测到图片，请上传图片")
ck("raw_text 保留", getattr(e, "raw_text", "") == "未检测到图片，请上传图片")

print()
if fails:
    print("FAILED: %s" % ", ".join(fails))
    sys.exit(1)
print("全部通过（v9.28 重试策略）")

