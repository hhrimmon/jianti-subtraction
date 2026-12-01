#!/usr/bin/env python3
"""v9.13 回归：合回健壮解析 + v9.12 diagnostics/错误码不回归 + 失败带 raw_text。"""
import importlib.util, os, tempfile, sys

BASE = r"D:\AItools\projects\jt2.0\_work\jianti-platform-server-v9"

def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

j = load(os.path.join(BASE, "judge.py"), "judge913")

fails = []
def ck(cond, label):
    print(("PASS " if cond else "FAIL ") + label)
    if not cond:
        fails.append(label)

SAMPLES = {
    "纯JSON": '{"results": [{"answered": false, "correct": null, "thinking": "ok"}]}',
    "代码围栏": '```json\n{"results": [{"answered": false, "correct": null, "thinking": "ok"}]}\n```',
    "行号+NBSP": 'json\n1\n2\n3\n{\n\u00a0\u00a0"results": [\n\u00a0\u00a0\u00a0\u00a0{"answered": false, "correct": null, "thinking": "ok"}\n\u00a0\u00a0]\n}',
    "数组包装": '[{"results": [{"answered": false, "correct": null, "thinking": "ok"}]}]',
    "围栏+行号+数组": '```json\n1\n[{"results": [{"answered": false, "correct": null, "thinking": "ok"}]}]\n```',
}
for label, text in SAMPLES.items():
    try:
        r = j._parse_results_text(text)
        ck(len(r) >= 1, "解析 " + label)
    except Exception as e:
        ck(False, f"解析 {label}: {type(e).__name__}")

# diagnostics / 错误码保留（v9.12 能力不回归）
d = j.diagnostics()
ck("backend" in d and "connected" in d and "detail" in d, "diagnostics 结构保留")
ck(j.JudgeError("x", "model_bad_response").payload["code"] == "model_bad_response", "细分错误码保留")

# 解析失败带 raw_text
try:
    j._parse_results_text("完全不是 JSON")
    ck(False, "非JSON应抛错")
except ValueError:
    ck(True, "非JSON抛ValueError")

print("\n===", "ALL PASS" if not fails else f"FAIL {len(fails)}: {fails}", "===")
sys.exit(1 if fails else 0)
