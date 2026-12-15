"""judge.py — Qwen 客户端 + stub（标准库 urllib，平台服务器端 v1）.

规则（手册 v2 §2.1、§4.1，任务书）：
- Qwen 是主链路；API Key 只从环境变量 QWEN_API_KEY 读，绝不写进代码、
  文档、日志、报错返回。
- 没有 Key -> stub 模式：返回明确的“模型未接通”错误，绝不编假答案、
  绝不编对错/思路/答案。调用方（gateway）据此把 job 置为 failed。
- 有 Key -> 调 DashScope OpenAI 兼容接口做一次图文判题；调不通也如实
  返回失败，不编答案。模型名到 API model id 的映射仍是骨架自定
  （N1 已定：部署时再定，开发阶段留空，不追这条），见 ASSUMPTIONS.md V1-A1。
- 测试模式（v6，Nyx 500）：JIANTI_TEST_MODE=1 且无 Key 时，网关改调
  mock_judge_result() 走模拟返回，思路／答案明标“测试模拟”、job 打
  mock 标记；测试模式关时无 Key 仍按上条报 model_not_connected。
"""
from __future__ import annotations

import base64
import json
import os
import re
import socket
import time
import urllib.error
import urllib.request

MODEL_NOT_CONNECTED = {
    "code": "model_not_connected",
    "message": "模型未接通：未配置 QWEN_API_KEY，判题服务不可用，未生成任何答案。",
}

# 产品模型名 -> DashScope 兼容接口 model id（骨架自定映射，见 ASSUMPTIONS.md N1）。
# JT Lite 2.0 是官方默认模型，但其 API id 未在 PRD/原型中给出，这里按
# “默认走 Qwen 视觉模型”映射；Nyx/浩爷定下真实 id 后只改这一张表。
API_MODEL_MAP = {
    "jt-lite-2.0": "qwen-vl-max",
    "deepseek-v4.1-flash": "deepseek-v4.1-flash",  # 非 Qwen 系：经 Qwen 兼容通道不一定能调通
    "qwen-3.8": "qwen-vl-plus",
    "doubao-seed-2.1-turbo": "doubao-seed-2.1-turbo",
    "kimi-k3.1-pro": "kimi-k3.1-pro",
}
DASH_SCOPE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"

# E2 修复（NYX 17）：判题端点/模型可由环境变量覆写，供内网 7863 接线；
# 不设这两个变量时与交付版行为完全一致（默认 DashScope + 映射表）。
JUDGE_API_URL = os.environ.get("JUDGE_API_URL", DASH_SCOPE_URL)


# 浩爷 2026-12-02 令：模型接口要能多路切换（本机网页桥挂了就换远端登录器）
# JUDGE_API_URLS=http://127.0.0.1:8766/v1/chat/completions,http://127.0.0.1:8767/v1/chat/completions
JUDGE_API_URLS_RAW = os.environ.get("JUDGE_API_URLS", "")


def _api_urls():
    """按配置返回候选模型接口；没配多路就退回单路 JUDGE_API_URL。"""
    urls = [u.strip() for u in (JUDGE_API_URLS_RAW or "").split(",") if u.strip()]
    return urls or [JUDGE_API_URL]
JUDGE_API_MODEL = os.environ.get("JUDGE_API_MODEL", "")

JUDGE_PROMPT = (
    # v9.26（2026-12-01 03:5x 复盘）：原来把「你是小学数学批改老师」放在最前面，
    # 网页版千问会照这个角色回一段批改散文（实测原文：「你好！我是小学数学批改老师。
    # 根据你提供的作业照片，批改结果如下…作答情况：answered=false…」），
    # 解析必然失败 → model_bad_response。改成**先立 JSON 硬约束再给角色**，
    # 并在末尾强调首尾字符，实测同一条桥能稳定拿回纯 JSON。
    "只输出一个 JSON 对象。不要输出任何解释、说明、问候或前后缀文字，"
    "不要用 markdown 代码块包裹。第一个字符必须是 { ，最后一个字符必须是 } 。"
    "看这张作业照片，照片里有几道题就判几道，只判最终结果，不判过程。"
    "先判每道题学生有没有作答：写了最终结果／算式／答案字迹的 answered=true；"
    "空白题、只抄了题目没作答的 answered=false（这种题只给思路，不判对错）。"
    "【思路 thinking 的硬要求】只用文字分步讲解题方法（设什么未知数、"
    "列什么关系式、怎么化简），最后一步停在“再做一步就得到结果”的地方。"
    "严禁在 thinking 里写出最终答案的数值或算到结果的等号链，"
    "绝对不要出现“解得x=...”“答案是...”“结果为...”这类泄露最终答案的内容；"
    "最终答案只能写在 answer 字段里。"
    "【禁止套话】不要输出“学生未作答”“该生未作答”“未作答”“空白”等评价学生的话；"
    "answered=false 的题也只写这道题该怎么解的思路，不评论学生做没做。"
    "JSON 格式："
    '{"results": [{"answered": true/false, "correct": true/false, '
    '"thinking": "分步方法，不含最终答案数值", '
    '"answer": "解题步骤逐行写，每一步单独一行，禁止使用 =>、→ 等箭头作分隔符；算到最终答案"}]}'
    "如果照片里没有可判的数学题，输出 {\"results\": []}。不要编造题目。"
)


MOCK_MARK = "【测试模拟数据，非真实模型输出】"


def mock_judge_result() -> dict:
    """测试模式专用模拟判题（v6，Nyx 500）。

    只在测试模式开（JIANTI_TEST_MODE=1）且无真 Key 时由网关调用，
    让 App 走完结果屏、扣卡、使用记录全链路；有真 Key 时不调用。
    返回与真实判题同结构的一道假题，思路与答案里明标“测试模拟”，
    job 上另打 mock=true／result_source="mock"，App 可凭字段区分，
    不得冒充真实模型输出。绝不在生产路径（测试模式关）里调用。
    """
    return {
        "results": [{
            "answered": True,
            "correct": True,
            "thinking": f"{MOCK_MARK}第一步：读题，确认这是一道加法题；"
                        "第二步：列式计算；第三步：验算结果。",
            "answer": f"{MOCK_MARK}3 + 4 = 7（模拟答案，仅供走通链路）。",
        }],
        "mock": True,
        "source": "mock",
    }


class ModelNotConnectedError(Exception):
    def __init__(self):
        super().__init__(MODEL_NOT_CONNECTED["message"])
        self.payload = MODEL_NOT_CONNECTED


class JudgeError(Exception):
    """判题失败。code 供网关写进 job.error.code，供 App 显示具体提示。

    v9.12（浩爷 2026-11-29）：错误提示不许笼统报「服务不可用」，按失败
    类别给细分码。默认仍 judge_failed，保持既有探针/客户端兼容。
    v9.13：raw_text 在解析失败时随异常带出，供网关落盘定位（之前 null）。
    """
    def __init__(self, message: str, code: str = "judge_failed",
                 raw_text: str | None = None):
        super().__init__(message)
        self.code = code
        self.raw_text = raw_text
        self.payload = {"code": code, "message": message}


def qwen_api_key() -> str | None:
    return os.environ.get("QWEN_API_KEY") or None


# ---- 判题后端（NYX 328 / 浩爷定：qw_bridge 千问网页桥优先，7864 从未通过弃用）----
# JUDGE_BACKEND: "openai"（默认，OpenAI 兼容 /v1/chat/completions，原链路不动）
#              | "qw_bridge"（v3.23 千问网页桥：POST 原始 JPEG -> {"ok","text"}）
BACKEND = os.environ.get("JUDGE_BACKEND", "openai").strip().lower()
BRIDGE_URL = os.environ.get("JUDGE_BRIDGE_URL", "").strip()


def _parse_bridge_urls(raw: str, single: str) -> list[str]:
    """v9.27（浩爷 2026-12-01 定 A+B 的 B）：支持多桥并行。

    JUDGE_BRIDGE_URLS=http://127.0.0.1:8001/solve,http://127.0.0.1:8002/solve
    未配置时退回单桥 JUDGE_BRIDGE_URL，行为与旧版完全一致。
    """
    urls = [u.strip() for u in (raw or "").split(",") if u.strip()]
    if not urls and single:
        urls = [single]
    return urls


BRIDGE_URLS = _parse_bridge_urls(os.environ.get("JUDGE_BRIDGE_URLS", ""), BRIDGE_URL)
# 浩爷 2026-12-01 令（A：超时提到 180 秒）。原 120 秒：桥单次判题实测 76–130 秒
# 漂移（大图 98 秒、慢时 130 秒），两台设备串行时后到的必然撞线。
# 客户端轮询同步到 180 秒（POLL_TIMEOUT_SECONDS），僵尸阈值 = 2×180 = 360 秒。
# 可用 JUDGE_TIMEOUT_SECONDS 覆写（部署时 key.env 里的旧值也要同步，否则 env 覆盖默认）。
JUDGE_TIMEOUT = int(os.environ.get("JUDGE_TIMEOUT_SECONDS", "180"))

_bridge_ok_cache = [0.0, False]


def _bridge_probe(url: str) -> dict | None:
    """探一个桥的 /health，返回 payload；不可达返回 None。不缓存。"""
    root = url.rsplit("/", 1)[0] if url else ""
    try:
        with urllib.request.urlopen(root + "/health", timeout=3) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:
        return None


def _healthy_bridges() -> list[str]:
    return [u for u in BRIDGE_URLS if (_bridge_probe(u) or {}).get("ok")]


def _bridge_health() -> bool:
    """qw_bridge 模式的探活：真探桥 /health（缓存 30 秒，不假绿）。

    v9.27：多桥时任一可用即算通（B：第二个桥进程并行）。
    """
    now = time.time()
    if now < _bridge_ok_cache[0]:
        return _bridge_ok_cache[1]
    ok = bool(_healthy_bridges())
    _bridge_ok_cache[0] = now + 30
    _bridge_ok_cache[1] = ok
    return ok


# 轮询序号：多桥时把并发打到不同桥上（A+B 的 B）
_bridge_rr = [0]


def _pick_bridges() -> list[str]:
    """按轮询顺序给出候选桥：优先健康的，健康的一个都没有时退回全部（让错误真实暴露）。"""
    if not BRIDGE_URLS:
        return []
    healthy = _healthy_bridges()
    pool = healthy or list(BRIDGE_URLS)
    n = len(pool)
    start = _bridge_rr[0] % n
    _bridge_rr[0] = (start + 1) % max(n, 1)
    return pool[start:] + pool[:start]


_openai_ok_cache = [0.0, False, []]  # [到期时间戳, 是否连通, 各端点健康明细]


def _openai_health_detail(url: str) -> dict:
    """v9.35（ABB 9080 id=2584③）：探一个 OpenAI 兼容端点的 /health。

    旧版只 GET 端点根，HTTP 层有响应就算通——8766 网页登录器在 qwen 桥
    全停时 `/` 与 `/v1/models` 都 200，网关却报 model_connected=true 假绿。
    现在优先读 `/health` JSON：必须 ok=true 且（若带 bridges 列表）至少一台
    桥 ok=true 才算真通。非自家端点没有 /health JSON 时，保留旧的
    「HTTP 层有响应即通」口径，不误伤通用 OpenAI 服务。
    """
    d = {"url": url, "ok": False}
    try:
        from urllib.parse import urlparse
        u = urlparse(url)
        health = f"{u.scheme}://{u.netloc}/health"
        try:
            with urllib.request.urlopen(health, timeout=3) as r:
                payload = json.loads(r.read().decode("utf-8"))
                d["status"] = getattr(r, "status", 200)
        except urllib.error.HTTPError as e:
            # /health 不存在但有 HTTP 响应：退回旧口径（服务在，只是没自查接口）
            d["status"] = e.code
            d["ok"] = True
            d["note"] = "无 /health JSON，按 HTTP 可达判通"
            return d
        if isinstance(payload, dict) and "ok" in payload:
            d["ok"] = bool(payload.get("ok"))
            d["reported_ok"] = bool(payload.get("ok"))
            bridges = payload.get("bridges")
            if isinstance(bridges, list) and bridges:
                items = [{"url": b.get("url"), "ok": bool(b.get("ok"))}
                         for b in bridges if isinstance(b, dict)]
                d["bridges"] = items
                d["healthy_bridges"] = sum(1 for b in items if b["ok"])
                if d["ok"] and d["healthy_bridges"] == 0:
                    d["ok"] = False
                    d["note"] = "自查报 ok=true 但所有桥 ok=false（假绿）"
        else:
            d["ok"] = True  # 通用 OpenAI 端点没有自家 /health 结构
            d["note"] = "无自查 JSON，按 HTTP 可达判通"
    except Exception as e:
        d["error"] = str(e)
    return d


def _openai_health() -> bool:
    """openai 后端探活：多路任一健康即通；缓存成功 60s/失败 30s。"""
    now = time.time()
    if now < _openai_ok_cache[0]:
        return _openai_ok_cache[1]
    details = [_openai_health_detail(u) for u in _api_urls()]
    ok = any(d.get("ok") for d in details)
    _openai_ok_cache[0] = now + (60 if ok else 30)
    _openai_ok_cache[1] = ok
    _openai_ok_cache[2] = details
    return ok


def is_connected() -> bool:
    if BACKEND == "qw_bridge":
        return bool(BRIDGE_URLS) and _bridge_health()
    return bool(qwen_api_key()) and _openai_health()


def diagnostics() -> dict:
    """v9.12 自查：模型服务逐项体检，返回可定位的结构化状态。

    解决「/health 假绿」——qw_bridge 进程活着、/health 报 ok，但浏览器
    headless-fallback / WORKER 卡死时，判题仍会超时。这里把后端类型、
    端点、探活结果、桥回包里的 browser/profile 等一并回传，死哪项看哪项。
    """
    d = {
        "backend": BACKEND,
        "connected": is_connected(),
        "model_configured": bool(BRIDGE_URLS) if BACKEND == "qw_bridge"
                            else bool(qwen_api_key()),
        "endpoint": (BRIDGE_URLS[0] if BACKEND == "qw_bridge" and BRIDGE_URLS
                     else BRIDGE_URL if BACKEND == "qw_bridge" else JUDGE_API_URL),
        "api_urls": _api_urls(),
        "timeout_seconds": JUDGE_TIMEOUT,
        "detail": {},
    }
    if BACKEND != "qw_bridge":
        # v9.35：把 openai 兼容端点逐路自查结果带出来，假绿一眼可见
        _openai_health()  # 确保缓存已填
        d["api_health"] = [dict(item) for item in _openai_ok_cache[2]]
        healthy_urls = [item["url"] for item in d["api_health"] if item.get("ok")]
        if not healthy_urls:
            d["warning"] = "模型端点自查失败（连不上、超时或底层桥全停）。"
    if BACKEND == "qw_bridge":
        d["endpoints"] = list(BRIDGE_URLS)
        d["bridges"] = []
        best = None
        for url in BRIDGE_URLS:
            payload = _bridge_probe(url)
            item = {"url": url, "ok": bool((payload or {}).get("ok"))}
            for k in ("bridge", "profile", "zones", "browser", "headless",
                      "desktop_reason"):
                if payload and k in payload:
                    item[k] = payload.get(k)
            d["bridges"].append(item)
            if item["ok"] and best is None:
                best = payload
        if best:
            d["detail"] = {k: best.get(k) for k in
                           ("ok", "bridge", "profile", "zones", "browser",
                            "headless", "desktop_reason")
                           if k in best}
            # browser=false 是判题后 _reset_browser() 把 page 置空的懒启动空闲态，
            # 不是故障：2026-11-29 实测大图判题中 17 次采样全 browser=false，
            # 判题照样 done（model 段 98s）。原来把它当 headless-fallback 告警，
            # 导致 model 长期 degraded / model_connected=false 的假红。真故障标志是
            # headless=true（回退无头、图挂不上）或 desktop_reason 非空（隐藏桌面没起来）。
            if best.get("headless") is True:
                d["warning"] = "桥在 headless-fallback 模式（浏览器无头/桌面切换失败），判题可能超时。"
            elif best.get("desktop_reason"):
                d["warning"] = "桥隐藏桌面未就绪：%s" % best.get("desktop_reason")
            if len(BRIDGE_URLS) > 1:
                d["healthy_bridges"] = len([b for b in d["bridges"] if b["ok"]])
        else:
            d["warning"] = "桥 /health 全部不可达：%s" % ", ".join(BRIDGE_URLS)
    else:
        d["detail"] = {"model": JUDGE_API_MODEL,
                       "key_configured": bool(qwen_api_key())}
        if not d["connected"]:
            d["warning"] = "模型端点探活失败（连不上或超时）。"
    return d


def judge_image(image_bytes: bytes, model_id: str = "jt-lite-2.0",
                timeout: int | None = None) -> dict:
    """一次输入一张照片，一次输出对错+思路+答案（结构见 JUDGE_PROMPT）。

    返回 {"results": [{"answered": bool, "correct": bool|None,
    "thinking": str, "answer": str}]}。answered=false 表示该题学生没作答
    （空白／只抄题），网关据此置 answer_status="unanswered" 且 correct 为空。
    后端未接通 raise ModelNotConnectedError；调用失败 raise JudgeError。
    任何失败路径都不返回编造的判题结果。
    timeout 不传时按后端取默认（openai 60s / qw_bridge 300s，可用
    JUDGE_TIMEOUT_SECONDS 覆写）。
    """
    if timeout is None:
        timeout = JUDGE_TIMEOUT
    deadline = time.monotonic() + timeout
    try:
        return _judge_once(image_bytes, model_id, timeout)
    except JudgeError as e:
        # v9.28（浩爷 2026-12-01 20 笔配对暴露的偶发）：模型偶尔不看图就
        # 回一段散文，解析必然失败。这类失真换一次就好，所以对
        # model_bad_response 再给一次机会；总耗时仍卡在 timeout 以内，
        # 不把客户端的 180 秒轮询顶穿。其他错误（超时/连不上/HTTP）不重试。
        remaining = int(deadline - time.monotonic())
        if getattr(e, "code", "") != "model_bad_response" or remaining < 40:
            raise
        return _judge_once(image_bytes, model_id, remaining)


def _openai_post(url: str, body: dict, key: str, timeout: int) -> dict:
    """向一个 OpenAI 兼容接口发一次请求，失败按错误类型抛 JudgeError。"""
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {key}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise JudgeError("大模型限流：网页账号今日额度已用完或请求过频，判题未完成。",
                             "rate_limited")
        raise JudgeError(f"模型服务返回 HTTP {e.code}，判题未完成。",
                         "model_http_error")
    except (TimeoutError, socket.timeout) as e:
        raise JudgeError(f"模型服务超时（{e}），判题未完成。", "model_timeout")
    except (urllib.error.URLError, OSError) as e:
        raise JudgeError(f"模型服务连接失败（{e}），判题未完成。",
                         "model_unavailable")


def _judge_once(image_bytes: bytes, model_id: str, timeout: int) -> dict:
    """按当前后端判一次（不做重试，重试策略在 judge_image 里）。"""
    if BACKEND == "qw_bridge":
        return _judge_image_bridge(image_bytes, timeout)
    key = qwen_api_key()
    if not key:
        raise ModelNotConnectedError()
    api_model = JUDGE_API_MODEL or API_MODEL_MAP.get(model_id, "qwen-vl-max")
    b64 = base64.b64encode(image_bytes).decode("ascii")
    body = {
        "model": api_model,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "image_url",
                 "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                {"type": "text", "text": JUDGE_PROMPT},
            ],
        }],
        "temperature": 0,
    }
    payload = None
    first_err = None
    urls = _api_urls()
    for _idx, _url in enumerate(urls):
        try:
            payload = _openai_post(_url, body, key, timeout)
            break
        except JudgeError as exc:
            # 一条路挂了就换下一条；全挂才把第一条的错误抛出去
            if first_err is None:
                first_err = exc
            if _idx + 1 < len(urls):
                print(f"[judge] 模型接口 {_url} 不可用（{exc.payload.get('code')}），"
                      f"切到下一条 {urls[_idx + 1]}", flush=True)
                continue
            raise first_err
    if payload is None:
        raise first_err or JudgeError("模型服务连接失败，判题未完成。", "model_unavailable")
    try:
        text = payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise JudgeError("模型返回无法解析为判题结果，判题未完成。",
                         "model_bad_response")
    try:
        results = _parse_results_text(text)
    except (ValueError, TypeError, json.JSONDecodeError):
        raise JudgeError("模型返回无法解析为判题结果，判题未完成。",
                         "model_bad_response", raw_text=text)
    sanitize_results_thinking(results)  # v9.40：确定性脱敏兜底（raw_text 保留原文供排查）
    return {"results": results, "raw_text": text}


def _strip_code_noise(t: str) -> str:
    """剥掉模型页面复制带来的噪声：NBSP、代码块语言标签、行号前缀。"""
    t = (t or "").replace("\u00a0", " ").replace("\u200b", "").replace("\ufeff", "")
    lines = []
    for line in t.splitlines():
        s = line.strip()
        if re.fullmatch(r"```[a-zA-Z]*", s) or s == "```":
            continue                     # 代码围栏
        if re.fullmatch(r"[a-zA-Z]{2,8}", s) and s.lower() in (
                "json", "javascript", "js", "text", "plaintext"):
            continue                     # 语言标签
        m = re.match(r"^\d{1,4}[.)]?\s+", s)
        if m:                            # 行号前缀 "1 " / "12."
            s = s[m.end():]
        lines.append(s)
    return "\n".join(lines)


def _extract_json_span(t: str):
    """从噪声文本里截出第一个完整 JSON 值（括号配对，跳过字符串内括号）。"""
    start = None
    for idx, ch in enumerate(t):
        if ch in "{[":
            start = idx
            break
    if start is None:
        return None
    depth = 0
    in_str = False
    esc = False
    for idx in range(start, len(t)):
        ch = t[idx]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch in "{[":
            depth += 1
        elif ch in "}]":
            depth -= 1
            if depth == 0:
                return t[start:idx + 1]
    return None


def _parse_results_text(text: str) -> list:
    """模型/桥返回的 text -> results 列表（v9.13 合回 v9.9 健壮解析）。

    兼容三类真实输入（NYX 1195 实测）：
    1) 纯 JSON 对象 {"results": [...]}；
    2) 数组包装 [{"results": [...]}] 或 [{"answered": ...}]；
    3) 页面复制噪声：```json 围栏、行号 1 2 3、NBSP。
    解析失败一律 ValueError（调用方转 JudgeError），绝不编结果。
    措辞校正（NYX 2026-11-30 id=1820）：v9.12 并非“整个解析回退/消失”——
    解析函数一直在，丢的只是噪声清洗（_strip_code_noise/_extract_json_span）
    与失败原文落盘（raw_model_text），只剩简单 json.loads，才导致真实流量
    model_bad_response 且抓不到现场。v9.13 把这两项合回，解析能力本就未断。
    """
    t = (text or "").strip()
    if t.startswith("```"):
        t = re.sub(r"^```[a-zA-Z]*\s*", "", t)
        t = re.sub(r"\s*```$", "", t)
    parsed = None
    for candidate in (t, _strip_code_noise(t)):
        if not candidate:
            continue
        try:
            parsed = json.loads(candidate)
            break
        except (ValueError, TypeError):
            span = _extract_json_span(candidate)
            if span:
                try:
                    parsed = json.loads(span)
                    break
                except (ValueError, TypeError):
                    parsed = None
    if parsed is None:
        raise ValueError("无法从模型文本中解析 JSON")
    if isinstance(parsed, list):
        if len(parsed) == 1 and isinstance(parsed[0], dict) and "results" in parsed[0]:
            parsed = parsed[0]
        elif parsed and all(isinstance(x, dict) for x in parsed):
            return parsed
        else:
            raise ValueError("results 不是列表")
    results = parsed.get("results", [])
    if not isinstance(results, list):
        raise ValueError("results 不是列表")
    return results


# thinking 脱敏（9080 id=3416 §4 / ABB 3431 审定，2026-12-15）：
# 模型偶尔在 thinking 尾句泄露最终答案数值（20 题回归 4/20：24÷6=4、x=3、商为5、4/4=1）。
# 提示词已反复强调不泄露但模型输出不稳，故加服务端确定性兜底。
# 硬约束（ABB 3431 转浩爷口径）：
#   1. 中间值要留——「移项得 4x=2」这类分步算式是过程的一部分，不能无差别砍「=数字」；
#   2. 只砍最终答案数值句——「解得 x=…」「答案是…」「结果为…」等以最终数值收尾的整句；
#   3. 收尾替换文案用「既得解」（对齐浩爷定稿）。
# v9.41 修复（WBI 02:13 急报 / job-f086bb、job-bb3f 两笔 423 回归）：v9.40 把
# 「得到」「所以」「故」等宽泛词当终局引导词整句删，纯方法描述
# （「得到x的值」「即可得到结果」）被删空，gateway nlp 段据此判 423「没有解题思路」。
# 改为手术式替换：只把真正带数值的终局短语换成「既得解」，方法描述与中间值一律保留；
# 并保证非空输入绝不被洗成空串。
_THINKING_SPLIT = re.compile(r"(?<=[\n。；;，,])")
# 终局短语：引导词 + 具体数值才算最终答案（纯方法句如「得到x的值」不含数值，不动）
_THINKING_FINAL_PHRASE = re.compile(
    r"(?:解得|答案是?|答案为|结果为|最终答案为?|商为|余为|即为|所以结果是?|"
    r"因此结果是?|结论是|故答案是?)\s*[a-zA-Z]?\s*[=＝]?\s*-?\d+(?:\.\d+)?")
_THINKING_MID_VALUE = re.compile(r"[a-zA-Z]\s*\d*\s*[=＝]|(?:\d+\s*[a-zA-Z])")
# 允许句尾标点：split 用后视保留分隔符，「24÷6=4，」末尾带逗号也要命中
_THINKING_FINAL_TAIL = re.compile(r"[=＝]\s*-?\d+(?:\.\d+)?[\s，,。；;]*$")


def sanitize_thinking(thinking):
    """确定性脱敏：手术式替换终局答案数值、保留分步中间值，收尾标『既得解』。
    非空输入绝不被洗成空串（否则 gateway nlp 段误判 423）。
    返回 (text, changed, removed_count)。
    """
    if thinking is None:
        return None, False, 0
    if not isinstance(thinking, str):
        thinking = str(thinking)
    original = thinking
    removed = 0
    out = []
    for seg in _THINKING_SPLIT.split(thinking):
        if not seg.strip():
            continue
        # 终局短语（解得x=3 / 商为5 / 故答案是1 / 所以结果是4）：整体替为「既得解」
        seg, n = _THINKING_FINAL_PHRASE.subn("既得解", seg)
        removed += n
        if not n:
            # 裸『=数值』收尾且不含中间量符号（24÷6=4 / 4/4=1）：只换收尾表达式
            m = _THINKING_FINAL_TAIL.search(seg)
            if m and not _THINKING_MID_VALUE.search(seg):
                trailing = re.match(r"[\s，,。；;]*$", seg[m.end():]).group(0)
                seg = seg[:m.start()] + "既得解" + trailing
                removed += 1
        out.append(seg.rstrip())
    clean = "\n".join(out).strip()
    # 保底：非空 thinking 洗空会触发 gateway 的 423「没有解题思路」，回退原文。
    if not clean and original.strip():
        clean, removed = original.strip(), 0
    return clean, (removed > 0), removed

def sanitize_results_thinking(results):
    """就地净化 results[*].thinking，返回被净化的题数（不修改 answer/correct）。"""
    changed = 0
    if not isinstance(results, list):
        return changed
    for r in results:
        if not isinstance(r, dict):
            continue
        clean, hit, _ = sanitize_thinking(r.get("thinking"))
        if hit:
            r["thinking"] = clean
            changed += 1
    return changed


def _judge_image_bridge(image_bytes: bytes, timeout: int) -> dict:
    """qw_bridge 后端（NYX 328 浩爷定）：POST 原始 JPEG -> {"ok","text"}。

    桥内提示词由 QW_PROMPT 覆写为 JUDGE_PROMPT 同款 JSON 指令（部署侧注入），
    返回 text 直接按 JSON 解析；失败路径一律 JudgeError，不编结果。

    v9.27（浩爷 2026-12-01 A+B 的 B）：多桥并行。按轮询顺序逐桥尝试，
    连不上/超时/桥报失败就换下一台；全部失败时抛第一台的错误（保留
    model_timeout / model_unavailable 的真实语义，不糊成一句）。
    """
    urls = _pick_bridges()
    if not urls:
        raise JudgeError("qw_bridge 未配置 JUDGE_BRIDGE_URL，判题未完成。",
                         "model_not_connected")
    first_err = None
    for url in urls:
        try:
            return _bridge_post(url, image_bytes, timeout)
        except JudgeError as e:
            if first_err is None:
                first_err = e
            if len(urls) == 1:
                raise
            continue
    raise first_err


def _bridge_post(url: str, image_bytes: bytes, timeout: int) -> dict:
    """向一台桥 POST 判题。"""
    req = urllib.request.Request(
        url,
        data=image_bytes,
        headers={"Content-Type": "image/jpeg"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        if e.code == 429:
            # 网页账号当日额度用完 / 上游限流：重试无意义，直接给 429 让端侧显示"账号额度用完"
            raise JudgeError("大模型限流：网页账号今日额度已用完或请求过频，判题未完成。",
                             "rate_limited")
        raise JudgeError(f"模型服务返回 HTTP {e.code}，判题未完成。",
                         "model_http_error")
    except (TimeoutError, socket.timeout) as e:
        raise JudgeError(f"模型服务超时（{e}），判题未完成。", "model_timeout")
    except (urllib.error.URLError, OSError) as e:
        raise JudgeError(f"模型服务连接失败（{e}），判题未完成。",
                         "model_unavailable")
    if not payload.get("ok"):
        raise JudgeError(f"模型服务返回失败：{str(payload)[:160]}，判题未完成。",
                         "model_bad_response")
    raw = payload.get("text") or ""
    try:
        results = _parse_results_text(raw)
    except (ValueError, TypeError, json.JSONDecodeError):
        raise JudgeError("模型返回无法解析为判题结果，判题未完成。",
                         "model_bad_response", raw_text=raw)
    sanitize_results_thinking(results)  # v9.40：确定性脱敏兜底（raw_text 保留原文供排查）
    return {"results": results, "raw_text": raw}
