#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""简题 WEB 转 API：把 43 上已登录的网页态（千问）封一层 OpenAI 兼容接口。

设计要点
- 只依赖标准库，不装 fastapi/uvicorn，端口 8766。
- 后端不是 API Key，而是本机已登录的浏览器：转发到 qw_bridge（127.0.0.1:8001 / :8002），
  由桥负责在网页里上传图片、贴提示词、取回文本。
- 兼容 OpenAI 的 /v1/models 与 /v1/chat/completions；支持 messages 里带图片：
    content: [{"type":"text","text":"..."},{"type":"image_url","image_url":{"url":"data:image/jpeg;base64,..."}}]
  也支持顶层 image_base64 简写。
- 提示词：取最后一条 user 文本作为网页提示词（X-Prompt-B64 交给桥覆盖桥内固定提示词），
  这样调用方可以自带判题提示词，和 API 模型行为一致。
- 鉴权：Authorization: Bearer <token>，token 从 api_token.txt 读（没有就生成一个 48 位）。

启动：python jianti_web_api.py [--port 8766]
"""

import argparse
import base64
import binascii
import json
import os
import secrets
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TOKEN_FILE = os.path.join(BASE_DIR, "api_token.txt")
DEFAULT_BRIDGES = "http://127.0.0.1:8001/solve,http://127.0.0.1:8002/solve"
VERSION = "1.0.0"

BRIDGES = [u.strip() for u in os.environ.get("WEB_API_BRIDGES", DEFAULT_BRIDGES).split(",") if u.strip()]
TIMEOUT = int(os.environ.get("WEB_API_TIMEOUT", "200"))
MODEL_ID = os.environ.get("WEB_API_MODEL", "qw-web")
MAX_IMAGE_BYTES = 8 * 1024 * 1024

_rr_lock = threading.Lock()
_rr = [0]


def load_token():
    tok = os.environ.get("WEB_API_TOKEN", "").strip()
    if tok:
        return tok
    try:
        with open(TOKEN_FILE, "r", encoding="utf-8") as f:
            tok = f.read().strip()
        if tok:
            return tok
    except OSError:
        pass
    tok = secrets.token_hex(24)
    try:
        with open(TOKEN_FILE, "w", encoding="utf-8") as f:
            f.write(tok)
    except OSError:
        pass
    return tok


TOKEN = load_token()


def _health(url):
    root = url.rsplit("/solve", 1)[0]
    try:
        with urllib.request.urlopen(root + "/health", timeout=4) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception:
        return None


def pick_bridge():
    """健康桥优先，轮询起点旋转；全不健康就按轮询顺序试。"""
    healthy = [u for u in BRIDGES if _health(u)]
    pool = healthy or BRIDGES
    if not pool:
        return None
    with _rr_lock:
        i = _rr[0] % len(pool)
        _rr[0] += 1
    return pool[i]


def call_bridge(image_bytes, prompt, timeout=TIMEOUT):
    """POST 图片到桥，带 X-Prompt-B64 覆盖提示词；返回 (ok, text, latency_ms, error)。"""
    order = []
    first = pick_bridge()
    if first:
        order.append(first)
    order += [u for u in BRIDGES if u not in order]
    last_err = "no bridge configured"
    t0 = time.time()
    for url in order:
        req = urllib.request.Request(url, data=image_bytes, method="POST")
        req.add_header("Content-Type", "image/jpeg")
        if prompt:
            req.add_header("X-Prompt-B64", base64.b64encode(prompt.encode("utf-8")).decode("ascii"))
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                payload = json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as exc:
            body = ""
            try:
                body = exc.read().decode("utf-8", "replace")[:400]
            except Exception:
                pass
            last_err = "bridge HTTP %s %s" % (exc.code, body)
            continue
        except (socket.timeout, TimeoutError) as exc:
            last_err = "bridge timeout: %s" % exc
            continue
        except Exception as exc:
            last_err = "bridge error: %s: %s" % (type(exc).__name__, exc)
            continue
        if not isinstance(payload, dict) or not payload.get("ok"):
            last_err = "bridge not ok: %s" % str(payload)[:300]
            continue
        text = payload.get("text") or ""
        if not text.strip():
            last_err = "bridge returned empty text"
            continue
        return True, text, int((time.time() - t0) * 1000), None
    return False, "", int((time.time() - t0) * 1000), last_err


def _decode_data_url(url):
    if not url:
        return None
    if url.startswith("data:"):
        try:
            head, b64 = url.split(",", 1)
        except ValueError:
            return None
        try:
            return base64.b64decode(b64)
        except (binascii.Error, ValueError):
            return None
    # 远程图片：抓下来（限制大小）
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            data = r.read(MAX_IMAGE_BYTES + 1)
        return data if len(data) <= MAX_IMAGE_BYTES else None
    except Exception:
        return None


def extract_request(body):
    """从 OpenAI 请求里取出 (prompt_text, image_bytes)。"""
    image = None
    prompt = ""
    raw = body.get("image_base64")
    if raw:
        try:
            image = base64.b64decode(raw.split(",", 1)[-1])
        except (binascii.Error, ValueError):
            image = None
    messages = body.get("messages") or []
    texts = []
    for msg in messages:
        if not isinstance(msg, dict):
            continue
        role = msg.get("role")
        content = msg.get("content")
        if isinstance(content, str):
            if role == "user":
                texts.append(content)
            continue
        if not isinstance(content, list):
            continue
        for part in content:
            if not isinstance(part, dict):
                continue
            ptype = part.get("type")
            if ptype in ("text", "input_text"):
                txt = part.get("text") or ""
                if role == "user":
                    texts.append(txt)
            elif ptype in ("image_url", "input_image"):
                holder = part.get("image_url") or part.get("image") or {}
                url = holder.get("url") if isinstance(holder, dict) else holder
                if isinstance(url, str) and url:
                    image = image or _decode_data_url(url)
    prompt = "\n\n".join(t for t in texts if t and t.strip()).strip()
    return prompt, image


class Handler(BaseHTTPRequestHandler):
    server_version = "JiantiWebAPI/" + VERSION
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        sys.stdout.write("[%s] %s\n" % (time.strftime("%H:%M:%S"), fmt % args))
        sys.stdout.flush()

    def _send(self, status, obj):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _auth_ok(self):
        got = (self.headers.get("Authorization") or "").strip()
        if not got.lower().startswith("bearer "):
            return False
        return got[7:].strip() == TOKEN

    def do_GET(self):
        path = self.path.split("?", 1)[0].rstrip("/") or "/"
        if path == "/health":
            bridges = []
            for url in BRIDGES:
                h = _health(url)
                bridges.append({"url": url, "ok": bool(h and h.get("ok")),
                                "bridge": (h or {}).get("bridge"),
                                "profile": (h or {}).get("profile")})
            return self._send(200, {"ok": any(b["ok"] for b in bridges), "version": VERSION,
                                    "backend": "web", "model": MODEL_ID, "bridges": bridges,
                                    "timeout_seconds": TIMEOUT})
        if path in ("/v1/models", "/models"):
            if not self._auth_ok():
                return self._send(401, {"error": {"message": "缺少或错误的 Authorization: Bearer <token>",
                                                  "type": "invalid_request_error", "code": "unauthorized"}})
            return self._send(200, {"object": "list", "data": [
                {"id": MODEL_ID, "object": "model", "created": int(time.time()), "owned_by": "jianti-web"}]})
        return self._send(404, {"error": {"message": "not found", "code": "not_found"}})

    def do_POST(self):
        path = self.path.split("?", 1)[0].rstrip("/")
        if path not in ("/v1/chat/completions", "/chat/completions"):
            return self._send(404, {"error": {"message": "not found", "code": "not_found"}})
        if not self._auth_ok():
            return self._send(401, {"error": {"message": "缺少或错误的 Authorization: Bearer <token>",
                                              "type": "invalid_request_error", "code": "unauthorized"}})
        try:
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length).decode("utf-8", "replace") or "{}")
        except Exception as exc:
            return self._send(400, {"error": {"message": "请求体不是合法 JSON：%s" % exc, "code": "bad_request"}})
        prompt, image = extract_request(body)
        if image is None:
            return self._send(400, {"error": {"message": "本接口需要一个图片（data URL 或 image_base64）。",
                                              "type": "invalid_request_error", "code": "empty_image"}})
        if len(image) > MAX_IMAGE_BYTES:
            return self._send(413, {"error": {"message": "图片超过 8MB。", "code": "payload_too_large"}})
        ok, text, latency_ms, err = call_bridge(image, prompt)
        if not ok:
            status = 504 if "timeout" in (err or "") else 502
            return self._send(status, {"error": {"message": "网页后端不可用：%s" % err,
                                                 "type": "upstream_error", "code": "model_unavailable"}})
        self._send(200, {
            "id": "chatcmpl-" + secrets.token_hex(12),
            "object": "chat.completion",
            "created": int(time.time()),
            "model": body.get("model") or MODEL_ID,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": text},
                         "finish_reason": "stop"}],
            "usage": {"prompt_tokens": len(prompt), "completion_tokens": len(text),
                      "total_tokens": len(prompt) + len(text)},
            "x_latency_ms": latency_ms,
            "x_backend": "web-bridge",
        })


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=int(os.environ.get("WEB_API_PORT", "8766")))
    ap.add_argument("--host", default=os.environ.get("WEB_API_HOST", "127.0.0.1"))
    args = ap.parse_args()
    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    srv.daemon_threads = True
    print("jianti web-api %s listening on http://%s:%d  bridges=%s  token=%s..." %
          (VERSION, args.host, args.port, BRIDGES, TOKEN[:6]), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
