# -*- coding: utf-8 -*-
"""probe_v915_weather.py — PRD v5.19 补丁 5 服务端天气加强探针（标准库 only）。

覆盖：
1. IP 反查只取城市级：西城区/北京市 -> 北京；不取区；不带后缀。
2. 主源 Open-Meteo 有值时不打备用源。
3. 主源返回 null -> 自动走 MET Norway 兜底取回温度与状况。
4. 主源抛异常 -> 同样走 MET Norway。
5. 两个源都拿不到 -> None / 空状况（/usage 显示 ---°C），不编数字。
6. 缓存口径不变：成功 30 分钟命中、失败短缓存 60 秒。
7. lockscreen_payload / usage_style 在带区名/主备切换下的完整行为。

跑法：python tests/probe_v915_weather.py；全 PASS exit 0，否则 exit 1。
"""
from __future__ import annotations

import json
import os
import ssl
import sys
import time
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import weather_memo as wm  # noqa: E402

PASS = 0
FAIL = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global PASS, FAIL
    if ok:
        PASS += 1
        print(f"PASS: {name} {detail}")
    else:
        FAIL += 1
        print(f"FAIL: {name} {detail}")


def main() -> int:
    # ---------- 1. 城市级提取 ----------
    check("城市级：西城区+北京市 -> 北京",
          wm._city_level("西城区", "北京市") == "北京")
    check("城市级：北京市 -> 北京（去市后缀）",
          wm._city_level("北京市") == "北京")
    check("城市级：北京 保持",
          wm._city_level("北京") == "北京")
    check("城市级：空输入 -> 空串",
          wm._city_level("", "北京市") == "")

    orig_geo = wm._geo_city_coords
    orig_wx = wm._wx_weather
    orig_met = wm._wx_weather_met
    orig_online = wm._online_ip_lookup
    orig_local = wm._local_ip_lookup
    orig_urlopen = wm.urllib.request.urlopen

    try:
        # ---------- 2. 主源有值时不打备用 ----------
        calls = {"geo": 0, "wx": 0, "met": 0}

        def geo_ok(city):
            calls["geo"] += 1
            return (39.9, 116.4)

        def wx_ok(lat, lon):
            calls["wx"] += 1
            return (3, 0)  # 晴

        def met_ok(lat, lon):
            calls["met"] += 1
            return (1, "晴")

        wm._geo_city_coords = geo_ok
        wm._wx_weather = wx_ok
        wm._wx_weather_met = met_ok
        wm._weather_cache.clear()
        wm._condition_cache.clear()
        t = wm.city_temperature("北京")
        check("主源：Open-Meteo 有值 -> 3°C", t == 3, f"got {t!r}")
        check("主源：不打 MET 备用源", calls["met"] == 0, f"met_calls={calls['met']}")
        check("主源：状况晴同缓存写入", wm.city_condition("北京") == "晴")

        # ---------- 3. 主源 null -> MET 兜底 ----------
        calls = {"wx": 0, "met": 0}

        def wx_null(lat, lon):
            calls["wx"] += 1
            return (None, None)

        wm._geo_city_coords = lambda city: (39.9, 116.4)
        wm._wx_weather = wx_null
        wm._wx_weather_met = met_ok
        wm._weather_cache.clear()
        wm._condition_cache.clear()
        t = wm.city_temperature("北京")
        check("备用：主源 null -> MET 取回 1°C", t == 1, f"got {t!r}")
        check("备用：主源与备用都实际调用",
              calls["wx"] == 1 and calls["met"] == 1,
              f"wx={calls['wx']} met={calls['met']}")
        check("备用：状况来自 MET", wm.city_condition("北京") == "晴")

        # ---------- 4. 主源抛异常 -> MET 兜底 ----------
        def wx_raise(lat, lon):
            raise RuntimeError("fake open-meteo down")

        def met_snow(lat, lon):
            return (-2, "小雪")

        wm._wx_weather = wx_raise
        wm._wx_weather_met = met_snow
        wm._weather_cache.clear()
        wm._condition_cache.clear()
        t = wm.city_temperature("北京")
        check("备用：主源抛异常 -> MET 取回 -2°C", t == -2, f"got {t!r}")
        check("备用：状况来自 MET（小雪）", wm.city_condition("北京") == "小雪")

        # ---------- 5. 双源皆无 -> None / 空串 ----------
        def met_none(lat, lon):
            return (None, "")

        wm._wx_weather = wx_null
        wm._wx_weather_met = met_none
        wm._weather_cache.clear()
        wm._condition_cache.clear()
        t = wm.city_temperature("北京")
        check("双无：温度 None（不编数字）", t is None, f"got {t!r}")
        check("双无：状况空串", wm.city_condition("北京") == "")
        u = wm.usage_style("北京")
        check("双无：/usage 显示 ---°C", u["temperature"] == "---°C",
              f"got {u['temperature']!r}")

        # ---------- 6. 缓存口径不变 ----------
        wm._wx_weather = wx_ok
        wm._wx_weather_met = met_ok
        calls2 = {"wx": 0}

        def wx_count(lat, lon):
            calls2["wx"] += 1
            return (3, 0)

        wm._wx_weather = wx_count
        wm._weather_cache.clear()
        wm._condition_cache.clear()
        wm.city_temperature("北京")
        wm.city_temperature("北京")
        check("缓存：30 分钟内第二次不打接口", calls2["wx"] == 1,
              f"calls={calls2['wx']}")
        exp_success = wm._weather_cache["北京"][0]
        check("缓存：成功 TTL = 1800 秒",
              abs(exp_success - (time.time() + wm.CACHE_WEATHER_TTL)) < 5,
              f"expire={exp_success!r}")
        wm._wx_weather = wx_null
        wm._wx_weather_met = met_none
        wm._weather_cache.clear()
        wm._condition_cache.clear()
        wm.city_temperature("上海")
        exp_fail = wm._weather_cache["上海"][0]
        check("缓存：失败短缓存 TTL = 60 秒",
              abs(exp_fail - (time.time() + 60)) < 5, f"expire={exp_fail!r}")

        # ---------- 7. 在线反查只取城市级 ----------
        import json as _json
        import urllib.request as _urlreq

        class FakeResp:
            def __init__(self, payload):
                self._p = payload

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return _json.dumps(self._p, ensure_ascii=False).encode("utf-8")

        orig_urlopen = _urlreq.urlopen
        wm._online_ip_lookup = orig_online  # 真函数，只挡 urlopen
        _urlreq.urlopen = lambda url, timeout=None: FakeResp({
            "status": "success", "query": "123.117.119.191",
            "city": "西城区", "regionName": "北京市"})
        wm._ip_cache.clear()
        c = wm._online_ip_lookup("123.117.119.191")
        check("反查：ip-api 区级 -> 城市级（北京）", c == "北京", f"got {c!r}")
        _urlreq.urlopen = orig_urlopen

        # ---------- 8. lockscreen 完整链路（在线反查已含城市级处理）----------
        wm._online_ip_lookup = lambda ip: "北京"  # 真函数内部经 _city_level 后即城市级
        wm._local_ip_lookup = lambda ip: ""
        wm._ip_cache.clear()
        wm._weather_cache.clear()
        wm._condition_cache.clear()
        wm._wx_weather = wx_null
        wm._wx_weather_met = met_ok
        os.environ.pop("JIANTI_LOCKSCREEN_CITY", None)  # 排除测试钩子干扰
        r = wm.lockscreen_payload("123.117.119.191")
        check("综合：IP -> 城市北京 + MET兜底温度 + MEMO有句",
              r["city"] == "北京" and r["temperature"] == 1
              and isinstance(r["memo"], str) and r["memo"] != "",
              f"got {r}")

        # ---------- 9. MET symbol 映射 ----------
        check("MET symbol：clearsky_day -> 晴", wm._met_condition("clearsky_day") == "晴")
        check("MET symbol：rainshowers_night -> 小雨",
              wm._met_condition("rainshowers_night") == "小雨")
        check("MET symbol：未知 -> 空串", wm._met_condition("unknown_xyz") == "")

        # ---------- 8. MET 证书链失败 -> 未验证 context 重试 ----------
        calls = {"normal": 0, "noverify": 0}
        def fake_urlopen(req, timeout=None, context=None):
            class R:
                def __enter__(self): return self
                def __exit__(self, *a): return False
                def read(self):
                    return json.dumps({"properties": {"timeseries": [
                        {"data": {"instant": {"details": {"air_temperature": 9}}}}
                    ]}}).encode("utf-8")
            if context is None:
                calls["normal"] += 1
                raise wm.urllib.error.URLError(
                    wm.ssl.SSLCertVerificationError(1, "CERTIFICATE_VERIFY_FAILED"))
            calls["noverify"] += 1
            assert context.verify_mode == wm.ssl.CERT_NONE
            return R()
        wm.urllib.request.urlopen = fake_urlopen
        wm._wx_weather_met = orig_met    # 取消前面的 stub，测真实函数
        mt, mc = wm._wx_weather_met(39.9, 116.4)
        check("MET 证书失败 -> noverify 重试成功", mt == 9 and calls == {"normal": 1, "noverify": 1},
              f"calls={calls}, t={mt}")

    finally:
        wm.urllib.request.urlopen = orig_urlopen
        wm._geo_city_coords = orig_geo
        wm._wx_weather = orig_wx
        wm._wx_weather_met = orig_met
        wm._online_ip_lookup = orig_online
        wm._local_ip_lookup = orig_local

    print(f"\n==== probe_v915_weather PASS {PASS} / FAIL {FAIL} ====")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
