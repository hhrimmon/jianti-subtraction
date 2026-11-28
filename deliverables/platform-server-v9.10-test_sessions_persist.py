#!/usr/bin/env python3
"""v9.10 会话落盘探针：登录 token 与管理校验状态在 Store 重建后仍有效。

用法：python3 tests/probe_sessions_persist.py
   进程内跑：临时目录建 Store，造账号→登录→验管理密码→save，
   再新建 Store 指向同一目录，断言旧 token 能取到 session、
   admin_verified=True、created_at 不变。不起 HTTP 服务，不需要 Key。
   退出码 0=通过，1=失败。
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

DATA_DIR = tempfile.mkdtemp(prefix="v910-sessions-")
os.environ["JIANTI_DATA_DIR"] = DATA_DIR

import users  # noqa: E402
from store import Store  # noqa: E402


def main():
    # 1）造账号 + 登录 + 管理密码校验，拿到 token
    s1 = Store()
    out = users.register(s1, "13800138010", "login123", "123456")
    token = out["token"]
    uid = out["user_id"]
    before = dict(s1.data["sessions"][token])
    s1.save()

    v = users.verify_admin_password(s1, uid, "123456", token=token)
    assert v["verified"] is True
    after_verify = dict(s1.data["sessions"][token])

    # 2）模拟网关重启：同目录新建 Store
    s2 = Store()
    loaded = s2.data["sessions"].get(token)
    print("token 落盘存在:", loaded is not None)
    print("落盘 session:", loaded)
    ok = (loaded is not None
          and loaded.get("user_id") == uid
          and loaded.get("admin_verified") is True
          and loaded.get("created_at") == before["created_at"])
    print("PASS: 重启后旧 token 仍有效且管理校验状态保留"
          if ok else "FAIL: 会话落盘未通过")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
