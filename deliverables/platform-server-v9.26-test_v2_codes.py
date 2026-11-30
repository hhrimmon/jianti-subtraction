#!/usr/bin/env python3
"""v9.25 探针：v2.0 业务错误码 + 402 板子校验绑定 + 404 语义收口。

对应 9080 id=2032（404 就是「8000 不接活儿」）、id=2034（402 只对板子，
板子使用时验绑定）、浩爷 2026-12-01 定稿的「简题错误码对照表-v2.0.md」。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(HERE)
sys.path.insert(0, BASE)

os.environ.pop("JUDGE_TIMEOUT_SECONDS", None)

import gateway as g           # noqa: E402
import server_config as cfg   # noqa: E402

fails = []


def ck(cond, label):
    print(("PASS " if cond else "FAIL ") + label)
    if not cond:
        fails.append(label)


# ---- 1. v2.0 码表：浩爷表里的每一段都要落在对的号段 ----
expect = {
    "unauthorized": 401,
    "terminal_not_bound": 402,
    "forbidden": 403,
    "admin_password_required": 403,
    "gateway_unavailable": 404,
    "empty_image": 412,
    "idempotency_key_missing": 412,
    "payload_too_large": 413,
    "unsupported_media_type": 414,
    "model_not_connected": 421,
    "model_bad_response": 422,
    "model_http_error": 422,
    "no_question": 422,
    "judge_failed": 423,
    "process_interrupted": 423,
    "model_timeout": 424,
    "poll_timeout": 425,
    "rate_limited": 429,
    "capture_failed": 431,
    "cancelled": 499,
}
for code, num in expect.items():
    got = cfg.v2_code(code)
    ck(got == num, f"v2_code({code}) = {num}（实际 {got}）")

# 表外码：有 fallback 用 fallback，没有则 500
ck(cfg.v2_code("invalid_range", 400) == 400, "表外码回落 fallback=400")
ck(cfg.v2_code("invalid_range") == 500, "表外码无 fallback 时回 500")

# 号段边界：不许出现 4xx 以外的号（除 499）
bad = {k: v for k, v in cfg.V2_ERROR_CODES.items() if not (400 <= v <= 499)}
ck(not bad, f"v2.0 表内全部落在 4xx 段（越界: {bad}）")

# ---- 2. gateway 的错误出口都用 v2.0 码，不再直接用 HTTP 状态码 ----
err = g._error_with_num("model_timeout", "超时")
ck(err["code_num"] == 424, f"_error_with_num(model_timeout).code_num=424（实际 {err['code_num']}）")
err = g._error_with_num("no_question", "没题")
ck(err["code_num"] == 422, f"_error_with_num(no_question).code_num=422（实际 {err['code_num']}）")

# _send_error：empty_image 是 HTTP 400 但业务码 412
class _FakeHandler:
    headers = {}

    def __init__(self):
        self.sent = None

    def _send(self, status, obj):
        self.sent = (status, obj)


def _send_error(exc):
    h = _FakeHandler()
    g.Handler._send_error(h, exc)
    return h.sent


status, obj = _send_error(g.ApiError("empty_image", "没有收到图片数据。"))
ck(status == 400, f"empty_image 的 HTTP 状态仍是 400（实际 {status}）")
ck(obj["error"]["code_num"] == 412,
   f"empty_image 的业务码 412（实际 {obj['error']['code_num']}）")

status, obj = _send_error(g.ApiError("terminal_not_bound", "没绑板子", 402))
ck(status == 402 and obj["error"]["code_num"] == 402, "402 状态与业务码一致")

# ---- 3. 404 语义：业务 404 全部让位，HTTP 404 只剩「网关不接活儿」 ----
src = open(os.path.join(BASE, "gateway.py"), encoding="utf-8").read()
for bad_code in ("job_not_found", "application_not_found", "terminal_not_found"):
    ck(f'"{bad_code}", "题目不存在。", 404)' not in src and
       f'ApiError("{bad_code}", "申请单不存在。", 404)' not in src and
       f'ApiError("{bad_code}", "该终端未绑定。", 404)' not in src,
       f"{bad_code} 不再用 HTTP 404")
ck('ApiError("not_found", f"没有这个接口' in src, "未知路由仍走 404（= 网关不认这个接口）")

# ---- 4. 402 板子识别：三路信号 ----
def _board(headers, tid):
    obj = object.__new__(g.Handler)
    obj.headers = headers
    return g.Handler._is_board_request(obj, tid)


ck(_board({"X-Client-Type": "board"}, "2040059832773436") is True, "显式头 X-Client-Type: board → 板子")
ck(_board({"User-Agent": "ESP32-P4/IDF5.4"}, "2040059832773436") is True, "UA 含 esp32 → 板子")
ck(_board({"User-Agent": "okhttp/4.9"}, "1040059832773436") is True, "设备号首位 1 → 板子")
ck(_board({"User-Agent": "okhttp/4.9"}, "2201021153659660") is False,
   "手机（首位 2、无板子信号）→ 不按板子处理")
ck(_board({}, "app-71774113") is False, "未带终端号的手机 → 不按板子处理")

# ---- 5. 版本与轮询码 ----
ck(g.VERSION == "9.7.12", f"VERSION=9.7.12（实际 {g.VERSION}）")
ck(cfg.POLL_TIMEOUT_CODE == "50401", "旧轮询超时码 50401 保留（端侧兼容）")
ck(cfg.POLL_TIMEOUT_CODE_V2 == 425, f"v2.0 轮询超时码 425（实际 {cfg.POLL_TIMEOUT_CODE_V2}）")

print("\n===", "ALL PASS" if not fails else f"FAIL {len(fails)}: {fails}", "===")
sys.exit(1 if fails else 0)
