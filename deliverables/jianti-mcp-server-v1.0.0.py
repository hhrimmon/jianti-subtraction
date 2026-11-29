# -*- coding: utf-8 -*-
"""简题 WebAI MCP server（浩爷 2026-11-29 令 (b)：从零搭标准 MCP server）。

设计（源 webai_mcp_feasibility.md §5.4/§7）：
  - MCP 只做"接入面"：list_models / chat / chat_with_files / status；
  - webUI 驱动不废弃 CDP：43 上底层走 qw_bridge（playwright persistent context，
    即 CDP 家族），本地开发/自测走 OpenAI 兼容端点（127.0.0.1:7863）；
  - 双后端由 env 决定，一把开关切换，不动既有 8001/9222/9223 端口。

环境变量：
  JIANTI_MCP_BACKEND   bridge | openai   （默认 openai）
  JIANTI_MCP_BRIDGE_URL qw_bridge /solve  （默认 http://127.0.0.1:8001/solve）
  JIANTI_MCP_BRIDGE_HEALTH qw_bridge /health
  JIANTI_MCP_OPENAI_URL   OpenAI 兼容端点（默认 http://127.0.0.1:7863/v1/chat/completions）
  JIANTI_MCP_OPENAI_MODEL 模型名（默认 minimax-m3.1-flash）
  JIANTI_MCP_OPENAI_KEY   API key（默认 sk-any，本地占位；真 Key 由浩爷本地提供）
  JIANTI_MCP_TIMEOUT      单次判题超时秒（默认 120，对齐 POLL_TIMEOUT_SECONDS）

启动：
  python jianti_mcp_server.py --transport sse --port 8765
  python jianti_mcp_server.py --transport stdio
"""
import os, sys, json, time, base64, urllib.request, urllib.error, socket

from fastmcp import FastMCP

VERSION = "1.0.0"
BACKEND = os.environ.get("JIANTI_MCP_BACKEND", "openai").strip().lower()
BRIDGE_URL = os.environ.get("JIANTI_MCP_BRIDGE_URL", "http://127.0.0.1:8001/solve")
BRIDGE_HEALTH = os.environ.get("JIANTI_MCP_BRIDGE_HEALTH", "http://127.0.0.1:8001/health")
OPENAI_URL = os.environ.get("JIANTI_MCP_OPENAI_URL", "http://127.0.0.1:7863/v1/chat/completions")
OPENAI_MODEL = os.environ.get("JIANTI_MCP_OPENAI_MODEL", "minimax-m3.1-flash")
OPENAI_KEY = os.environ.get("JIANTI_MCP_OPENAI_KEY", "sk-any")
TIMEOUT = int(os.environ.get("JIANTI_MCP_TIMEOUT", "120"))

mcp = FastMCP(
    "jianti-webai",
    instructions="简题判题 WebAI 接入面。底层 webUI 驱动用 playwright+CDP（43 qw_bridge），"
                 "本地自测走 OpenAI 兼容端点。CDP 通道不废弃。",
    version=VERSION,
)


def _http(url, data=None, headers=None, method=None, timeout=None):
    body = None
    if data is not None:
        body = data if isinstance(data, bytes) else json.dumps(data).encode("utf-8")
    h = dict(headers or {})
    req = urllib.request.Request(url, data=body, headers=h, method=method)
    to = timeout or TIMEOUT
    try:
        with urllib.request.urlopen(req, timeout=to) as r:
            raw = r.read().decode("utf-8", "replace")
            try:
                return r.status, json.loads(raw)
            except Exception:
                return r.status, {"raw": raw}
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, {"raw": raw}


def _openai_chat(prompt, images_b64=None, timeout=None):
    """OpenAI 兼容端点：文字 + 可选 base64 图片（data URL）。"""
    content = []
    if prompt:
        content.append({"type": "text", "text": prompt})
    for b64 in (images_b64 or []):
        content.append({"type": "image_url",
                        "image_url": {"url": "data:image/jpeg;base64," + b64}})
    if not content:
        content = [{"type": "text", "text": ""}]
    payload = {"model": OPENAI_MODEL, "messages": [{"role": "user", "content": content}],
               "temperature": 0, "max_tokens": 2048}
    code, obj = _http(OPENAI_URL, payload,
                      {"Content-Type": "application/json", "Authorization": "Bearer " + OPENAI_KEY},
                      method="POST", timeout=timeout)
    if code != 200:
        return {"ok": False, "code": code, "error": obj}
    try:
        text = obj["choices"][0]["message"]["content"]
    except Exception:
        text = json.dumps(obj, ensure_ascii=False)
    return {"ok": True, "backend": "openai", "model": OPENAI_MODEL, "text": text}


def _bridge_chat(prompt, images_b64=None, timeout=None):
    """qw_bridge：raw JPEG POST /solve，底层 playwright persistent context(CDP)。"""
    if not images_b64:
        return {"ok": False, "code": 400,
                "error": "bridge 后端需要至少一张 JPEG 图片（base64）。"}
    image = base64.b64decode(images_b64[0])
    # HTTP header 只能 latin-1，中文 prompt 直接放 X-Prompt 会
    # UnicodeEncodeError('latin-1' codec)。改 base64 ASCII 安全传输；
    # qw_bridge /solve 用固定 prompt_qw.txt，此 header 仅作记录/扩展。
    prompt_b64 = base64.b64encode((prompt or "").encode("utf-8")).decode("ascii")
    code, obj = _http(BRIDGE_URL, image,
                      {"Content-Type": "image/jpeg", "X-Prompt-B64": prompt_b64},
                      method="POST", timeout=timeout)
    if code != 200:
        return {"ok": False, "code": code, "error": obj}
    # 桥返回 {"ok":true,"text":...,"latency_ms":...}
    return {"ok": bool(obj.get("ok")), "backend": "bridge",
            "text": obj.get("text") or "", "latency_ms": obj.get("latency_ms"),
            "raw": obj if not obj.get("ok") else None}


@mcp.tool
def status() -> dict:
    """查 MCP server 与底层 webUI 驱动（CDP 桥 / OpenAI 端点）是否可用。"""
    out = {"ok": True, "mcp_version": VERSION, "backend": BACKEND,
           "cdp_preserved": True, "timeout_seconds": TIMEOUT}
    if BACKEND == "bridge":
        s = socket.socket(); s.settimeout(1.5)
        try:
            s.connect(("127.0.0.1", 8001)); out["bridge_port_open"] = True
        except Exception:
            out["bridge_port_open"] = False
        finally:
            s.close()
        try:
            code, obj = _http(BRIDGE_HEALTH, timeout=3)
            out["bridge_health"] = {"code": code, **obj}
        except Exception as e:
            out["bridge_health"] = {"error": repr(e)}
    else:
        out["openai_url"] = OPENAI_URL
        out["openai_model"] = OPENAI_MODEL
    return out


@mcp.tool
def list_models() -> list:
    """列出当前可用的判题通道（MCP 接入面的模型清单）。"""
    return [{"id": BACKEND, "name": BACKEND, "driver": "playwright+CDP" if BACKEND == "bridge" else "openai-compatible",
             "default": True, "timeout_seconds": TIMEOUT}]


@mcp.tool
def chat(prompt: str, timeout_seconds: int = None) -> dict:
    """纯文字问答：把 prompt 发给底层 webUI 驱动，返回模型原文（MJPEG 无关）。"""
    to = timeout_seconds or TIMEOUT
    if BACKEND == "bridge":
        return _bridge_chat(prompt, [], to)
    return _openai_chat(prompt, [], to)


@mcp.tool
def chat_with_files(prompt: str, images_base64: list[str], timeout_seconds: int = None) -> dict:
    """带图判题：prompt + 一张或多张 JPEG(base64)，返回模型原文。
    43 上底层走 qw_bridge（CDP）；本地走 OpenAI 兼容 vision 端点。"""
    to = timeout_seconds or TIMEOUT
    if BACKEND == "bridge":
        return _bridge_chat(prompt, images_base64, to)
    return _openai_chat(prompt, images_base64, to)


if __name__ == "__main__":
    transport = "sse"
    port = 8765
    host = "127.0.0.1"
    if "--transport" in sys.argv:
        transport = sys.argv[sys.argv.index("--transport") + 1]
    if "--port" in sys.argv:
        port = int(sys.argv[sys.argv.index("--port") + 1])
    if "--host" in sys.argv:
        host = sys.argv[sys.argv.index("--host") + 1]
    # show_banner=False：避开 fastmcp 启动时的 PyPI 版本检查（本机代理/truststore
    # 会触发 RecursionError，见 _check_version→httpx2→truststore 递归栈）。
    if transport == "stdio":
        mcp.run(transport="stdio", show_banner=False)
    else:
        mcp.run(transport="sse", host=host, port=port, show_banner=False)
