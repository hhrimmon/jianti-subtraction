# -*- coding: utf-8 -*-
"""v9.27 探针：多桥并行（A+B 的 B）+ 超时 180 秒（A）。

浩爷 2026-12-01 令：A 网关/客户端超时 120→180 秒；B 起第二个桥进程并行。
本探针锁死：
  1. JUDGE_BRIDGE_URLS 解析（逗号分隔）、单桥回退、空配置；
  2. 轮询选桥会轮换（第二个请求先打另一台）；
  3. 只有一台健康时只打健康的那台；
  4. 全部不健康时退回全部（让错误真实暴露，不假装没配置）；
  5. 判题失败切换：第一台连不上 → 自动换第二台成功；
  6. 全部失败 → 抛第一台的错误码（保留 model_unavailable / model_timeout 语义）；
  7. /diagnostics 多桥逐台状态 + healthy_bridges 计数；
  8. POLL_TIMEOUT_SECONDS=180、STALE_JOB_MAX_AGE=360、JUDGE_TIMEOUT 默认 180。

运行：python tests/probe_v927_bridge_pool.py   （exit 0 = 通过）
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.pop("JUDGE_TIMEOUT_SECONDS", None)
os.environ["JUDGE_BACKEND"] = "qw_bridge"
os.environ["JUDGE_BRIDGE_URLS"] = "http://127.0.0.1:8001/solve,http://127.0.0.1:8002/solve"

FAILS = []


def ck(cond, name, extra=""):
    if cond:
        print("  PASS  %s" % name)
    else:
        print("  FAIL  %s  %s" % (name, extra))
        FAILS.append(name)


A = "http://127.0.0.1:8001/solve"
B = "http://127.0.0.1:8002/solve"


def main():
    import judge as j
    import server_config as cfg
    import gateway as g

    print("[1] URL 解析")
    ck(j.BRIDGE_URLS == [A, B], "两条桥按序解析", j.BRIDGE_URLS)
    ck(j._parse_bridge_urls("", "http://x/solve") == ["http://x/solve"],
       "未配 URLS 时回退单桥")
    ck(j._parse_bridge_urls("", "") == [], "全空返回空列表")
    ck(j._parse_bridge_urls(" a/solve , b/solve ,, ", "") == ["a/solve", "b/solve"],
       "去空段与首尾空格", j._parse_bridge_urls(" a/solve , b/solve ,, ", ""))

    print("[2] 轮询换桥")
    j._bridge_rr[0] = 0
    seen = []
    for _ in range(4):
        seen.append(j._pick_bridges()[0])
    ck(seen == [A, B, A, B], "轮询顺序 A,B,A,B", seen)

    print("[3] 只有一台健康")
    j._bridge_probe = lambda url: ({"ok": True} if url == B else None)
    picked = [j._pick_bridges()[0] for _ in range(3)]
    ck(picked == [B, B, B], "只打健康的 B", picked)
    ck(j._bridge_health() is True, "任一健康即 connected")
    j._bridge_ok_cache[0] = 0.0

    print("[4] 全部不健康退回全部")
    j._bridge_probe = lambda url: None
    j._bridge_ok_cache[0] = 0.0
    ck(len(j._pick_bridges()) == 2, "退回全部两台")
    ck(j._bridge_health() is False, "全不健康 = disconnected")
    j._bridge_ok_cache[0] = 0.0

    print("[5] 判题失败切换")
    calls = []

    def fake_post(url, data, timeout):
        calls.append(url)
        if url == A:
            raise j.JudgeError("模型服务连接失败（模拟），判题未完成。", "model_unavailable")
        return {"results": [{"answered": False, "correct": None,
                             "thinking": "思路", "answer": "3+4=7"}],
                "raw_text": '{"results":[]}'}

    j._bridge_probe = lambda url: {"ok": True}
    j._bridge_ok_cache[0] = 0.0
    j._bridge_post = fake_post
    j._bridge_rr[0] = 0            # 先打 A → 失败 → 换 B
    out = j._judge_image_bridge(b"\xff\xd8\xff", 30)
    ck(calls == [A, B], "第一台失败自动换第二台", calls)
    ck(out["results"][0]["answer"] == "3+4=7", "换桥后拿到结果")

    print("[6] 全部失败抛第一台的错误")
    calls.clear()

    def fake_fail(url, data, timeout):
        calls.append(url)
        if url == A:
            raise j.JudgeError("模型服务超时（模拟）", "model_timeout")
        raise j.JudgeError("模型服务连接失败（模拟）", "model_unavailable")

    j._bridge_post = fake_fail
    j._bridge_rr[0] = 0
    try:
        j._judge_image_bridge(b"\xff\xd8\xff", 30)
        ck(False, "全失败应抛错")
    except j.JudgeError as e:
        ck(e.code == "model_timeout", "错误码保留第一台（model_timeout）", e.code)
    ck(len(calls) == 2, "两台都试过", calls)

    print("[7] diagnostics 多桥")
    j._bridge_probe = lambda url: ({"ok": True, "bridge": "qw-web-21-uploadretry",
                                    "profile": "hao3b" if url == B else "hao3",
                                    "headless": False, "desktop_reason": None,
                                    "browser": False, "zones": ["hao3"]}
                                   if url == B else None)
    j._bridge_ok_cache[0] = 0.0
    d = j.diagnostics()
    ck(d["endpoints"] == [A, B], "endpoints 两条")
    ck(len(d["bridges"]) == 2, "bridges 逐台")
    ck(d["bridges"][0]["ok"] is False and d["bridges"][1]["ok"] is True,
       "逐台 ok 正确", [b["ok"] for b in d["bridges"]])
    ck(d.get("healthy_bridges") == 1, "healthy_bridges=1", d.get("healthy_bridges"))
    ck(d["connected"] is True, "一台健康即 connected")
    ck(d["timeout_seconds"] == 180, "diagnostics timeout=180", d["timeout_seconds"])

    print("[8] 超时 180 秒（A）")
    ck(cfg.POLL_TIMEOUT_SECONDS == 180, "POLL_TIMEOUT_SECONDS=180",
       cfg.POLL_TIMEOUT_SECONDS)
    ck(j.JUDGE_TIMEOUT == 180, "JUDGE_TIMEOUT 默认 180", j.JUDGE_TIMEOUT)
    ck(g.STALE_JOB_MAX_AGE_SECONDS == 360, "STALE_JOB_MAX_AGE=360",
       g.STALE_JOB_MAX_AGE_SECONDS)
    ck(g.POLL_TIMEOUT_SECONDS == 180, "gateway poll 提示 180", g.POLL_TIMEOUT_SECONDS)

    print()
    if FAILS:
        print("FAILED %d 项: %s" % (len(FAILS), ", ".join(FAILS)))
        return 1
    print("ALL PASS (probe_v927_bridge_pool)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
