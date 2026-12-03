#!/usr/bin/env python3
"""D 任务探针：/lockscreen 加 condition 字段（浩爷 852 令，NYX 860/872 派）。
- WMO weather_code -> 中文（≤5字）；取不到返空、不阻塞。
- 用桩替换网络调用，不起服务、不用真网络。退出码 0=通过。
"""
import os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ["JIANTI_DATA_DIR"] = tempfile.mkdtemp(prefix="v9-condition-")

import weather_memo as wm

def main():
    # 1) WMO code 映射：晴/多云/阴/小雨/雷阵雨/雪，≤5字，未知返空
    cases = {0:"晴", 1:"晴", 2:"多云", 3:"阴", 45:"雾", 51:"小雨",
             61:"小雨", 63:"中雨", 65:"大雨", 80:"小雨", 95:"雷阵雨", 71:"小雪"}
    ok = True
    for code, want in cases.items():
        got = wm.weathercode_to_condition(code)
        if got != want:
            print(f"FAIL code={code} -> {got!r}, want {want!r}")
            ok = False
    for code in (None, "", "x", 999):
        got = wm.weathercode_to_condition(code)
        if got != "":
            print(f"FAIL unknown code={code!r} -> {got!r}, want ''")
            ok = False
    if any(len(v) > 5 for v in cases.values()):
        print("FAIL 映射超过 5 字"); ok = False

    # 2) lockscreen_payload 带 condition，取不到返空、不阻塞
    orig_geo, orig_wx = wm._geo_city_coords, wm._wx_weather
    wm._weather_cache.clear()
    wm._geo_city_coords = lambda city: (39.9, 116.4)
    orig_met = wm._wx_weather_met
    wm._wx_weather = lambda lat, lon: (27, 2)  # code=2 多云
    wm._wx_weather_met = lambda lat, lon: (None, "")  # 补丁5：主源有值不打备用
    try:
        os.environ["JIANTI_LOCKSCREEN_CITY"] = "北京"
        p = wm.lockscreen_payload("127.0.0.1")
        print("payload:", p)
        ok = ok and p.get("temperature") == 27 and p.get("condition") == "多云"
        # 温度失败 -> condition 空、不抛（主备都失败）
        wm._wx_weather = lambda lat, lon: (None, None)
        wm._wx_weather_met = lambda lat, lon: (None, "")
        wm._weather_cache.clear()
        wm._condition_cache.clear()
        p2 = wm.lockscreen_payload("127.0.0.1")
        print("payload(fail):", p2)
        ok = ok and p2.get("temperature") is None and p2.get("condition") == ""
    finally:
        wm._geo_city_coords, wm._wx_weather = orig_geo, orig_wx
        wm._wx_weather_met = orig_met
        os.environ.pop("JIANTI_LOCKSCREEN_CITY", None)

    print("PASS: /lockscreen condition 映射/兜底全过" if ok else "FAIL: condition 探针未通过")
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
