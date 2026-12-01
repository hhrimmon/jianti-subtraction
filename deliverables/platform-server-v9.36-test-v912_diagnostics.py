#!/usr/bin/env python3
"""v9.12 自查探针：/health 与 /diagnostics 真查四项 + JudgeError 细分码。

用法：python3 tests/probe_v912_diagnostics.py
    进程内跑：临时目录建 Store 冒充 gateway.store，直接调
    gateway._self_diagnostics()；judge.JudgeError 的 code 逐项断言。
    退出码 0=通过，1=失败。
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

DATA_DIR = tempfile.mkdtemp(prefix="v912-diag-")
os.environ["JIANTI_DATA_DIR"] = DATA_DIR

import gateway  # noqa: E402
import judge  # noqa: E402
import users  # noqa: E402
from store import Store  # noqa: E402


def main():
    gateway.store = Store()
    # 造一个登录会话，让 sessions.json 真的落盘
    out = users.register(gateway.store, "13800138011", "login123", "123456")
    gateway.store.save()
    token = out["token"]
    assert token in gateway.store.data["sessions"]

    diag = gateway._self_diagnostics()
    print("healthy:", diag["healthy"])
    print("checks:", list(diag["checks"]))
    for k, v in diag["checks"].items():
        print(f"  {k}: {v['status']}")

    ok = True
    # 探针进程没加载 key.env：模型未配置→dead 是正确行为（死哪项报哪项），
    # 不能苛求 healthy=True；断言的是四项齐全 + 网关/库/会话真查通过。
    ok &= set(diag["checks"]) == {"gateway", "model", "database", "sessions"}
    ok &= diag["checks"]["gateway"]["status"] == "ok"
    ok &= diag["checks"]["database"]["status"] == "ok"
    ok &= diag["checks"]["sessions"]["status"] == "ok"
    ok &= diag["checks"]["sessions"]["detail"]["persisted"] is True
    ok &= diag["checks"]["sessions"]["detail"]["count"] == 1
    ok &= diag["checks"]["model"]["status"] in ("ok", "degraded", "dead")
    # 桥假绿（browser=false）必须报 degraded，不让 model_connected 蒙混过关
    import gateway as gw2
    _real_diag = judge.diagnostics
    try:
        judge.diagnostics = lambda: {
            "backend": "qw_bridge", "connected": True,
            "detail": {"browser": False},
            "warning": "桥进程在但浏览器未就绪（headless-fallback），判题会超时。"}
        fake = gateway._self_diagnostics()
        print("假绿场景 model:", fake["checks"]["model"]["status"],
              "healthy:", fake["healthy"])
        ok &= fake["checks"]["model"]["status"] == "degraded"
        ok &= fake["healthy"] is True  # degraded 不误判为死
    finally:
        judge.diagnostics = _real_diag
    # 死哪项报哪项：Store 未初始化时 database/sessions 必须 dead
    gateway.store = None
    dead_diag = gateway._self_diagnostics()
    ok &= dead_diag["healthy"] is False
    ok &= dead_diag["checks"]["database"]["status"] == "dead"
    ok &= dead_diag["checks"]["sessions"]["status"] == "dead"
    print("store=None 时:", dead_diag["healthy"],
          dead_diag["checks"]["database"]["status"],
          dead_diag["checks"]["sessions"]["status"])

    # JudgeError 细分码
    codes = {}
    for msg, code in [("超时", "model_timeout"),
                      ("连接", "model_unavailable"),
                      ("HTTP 500", "model_http_error"),
                      ("解析", "model_bad_response"),
                      ("默认", "judge_failed")]:
        e = judge.JudgeError(msg, code)
        codes[code] = e.payload["code"]
    print("错误码:", codes)
    ok &= all(k == v for k, v in codes.items())

    print("PASS: v9.12 自查四项 + 细分错误码" if ok
          else "FAIL: v9.12 自查探针未通过")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
