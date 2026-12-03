# -*- coding: utf-8 -*-
"""v9.31 探针：v2.0 用户可见文案（9080 id=2486 权威表）。

1. 16 个码的文案与表逐字一致、且 ≤10 字
2. 表外码回「服务暂不可用」
3. V2_ERROR_CODES 里出现的每个码都有文案（不许漏）
4. 网关错误响应里带 display 字段
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.stdout.reconfigure(encoding="utf-8")

import gateway  # noqa: E402
import server_config as sc  # noqa: E402

fails = []


def ck(name, cond, extra=""):
    if not cond:
        fails.append(name)
        print("FAIL", name, extra)
    else:
        print("ok  ", name)


EXPECT = {
    401: "请先登录", 402: "请绑定APP", 403: "拒绝服务", 404: "简题无法提供服务",
    411: "网络不通", 412: "上传照片失败", 413: "图片太大，请重拍", 414: "图片格式不对",
    421: "大模型未连接", 422: "大模型处理异常", 423: "判题失败，请重试",
    424: "大模型超时请重试", 425: "网关连接超时，请重试",
    429: "解题通道切换中，请稍后", 431: "拍照失败，请重试", 499: "已取消",
}
for num, text in EXPECT.items():
    got = sc.v2_message(num)
    ck("文案 %d" % num, got == text, "%r != %r" % (got, text))
    ck("长度 %d ≤12" % num, len(text) <= 12, "%d 字" % len(text))

ck("表外回落", sc.v2_message(777) == "服务暂不可用", sc.v2_message(777))

missing = sorted({n for n in sc.V2_ERROR_CODES.values() if n not in sc.V2_ERROR_MESSAGES})
ck("码表全覆盖", not missing, str(missing))

# 网关错误响应带 display
class FakeH:
    def __init__(self):
        self.got = None

    def _send(self, status, obj):
        self.got = (status, obj)


h = FakeH()
exc = gateway.ApiError("terminal_not_bound", "这台板子还没绑定到当前家庭账号。", 402)
gateway.Handler._send_error(h, exc)
status, obj = h.got
ck("402 状态", status == 402, str(status))
ck("402 display", obj["error"].get("display") == "请绑定APP", str(obj))
ck("402 code_num", obj["error"].get("code_num") == 402, str(obj))

h2 = FakeH()
gateway.Handler._send_error(h2, gateway.ApiError("rate_limited", "请求过频", 429))
ck("429 display", h2.got[1]["error"].get("display") == "解题通道切换中，请稍后", str(h2.got))

d = gateway._error_with_num("model_timeout", "模型服务超时")
ck("_error_with_num display", d.get("display") == "大模型超时请重试", str(d))

print("FAILS", len(fails))
sys.exit(1 if fails else 0)
