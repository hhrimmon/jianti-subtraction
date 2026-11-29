# -*- coding: utf-8 -*-
"""v9.11 回归：App 登录后不绑终端、甚至不带 X-Terminal-Id 也能 POST /solve 202。"""
import json, os, sys, tempfile, http.client, threading
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import store as store_mod
import gateway as gateway_mod
from models import new_user

JPEG = open(r"D:\AItools\projects\jt2.0\_work\dsh-verify-20261116\probe_1x1.jpg", "rb").read()
def main():
    tmp = tempfile.mkdtemp(prefix="v911-nobind-")
    os.environ["JIANTI_DATA_DIR"] = tmp
    store = store_mod.Store(tmp)
    store.cwd = tmp
    store_mod.store = store
    gateway_mod.store = store
    # 造一个只登录、不绑任何终端的家庭账号
    user = new_user("13900000001", "", "", "", "", "71774113", 1)
    store.data["users"][user["id"]] = user
    store.data["users_by_phone"]["13900000001"] = user["id"]
    store.data["sessions"]["appsessiontoken"] = {"user_id": user["id"], "created_at": "2026-11-29T00:00:00"}
    store.data["families"]["71774113"] = {"family_id": "71774113", "next_terminal_no": 1, "owner_user_id": user["id"], "status": "virtual"}
    # 桩模型：不真调
    gateway_mod._run_judge = lambda job_id, image: None
    store.save()

    # 起本地服务
    from http.server import ThreadingHTTPServer
    class Quiet(gateway_mod.Handler):
        def log_message(self, *a): pass
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]

    def post(path, headers, body):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        conn.request("POST", path, body=body, headers=headers)
        r = conn.getresponse(); data = r.read().decode("utf-8", "replace")
        code = r.status; conn.close(); return code, data

    base = {"Authorization": "Bearer appsessiontoken", "Content-Type": "image/jpeg",
            "Content-Length": str(len(JPEG))}
    # A：完全不带 X-Terminal-Id
    ha = dict(base); ha["Idempotency-Key"] = "v911-probe-a"
    code, data = post("/solve", ha, JPEG)
    print("A 无 X-Terminal-Id:", code, data[:180])
    assert code == 202, "A 必须 202，实际 %d %s" % (code, data)
    # B：带一个未绑定的终端 ID（首位 9，旧版必 403）
    h = dict(base); h["X-Terminal-Id"] = "9999059832773436"; h["Idempotency-Key"] = "v911-probe-b"
    code, data = post("/solve", h, JPEG)
    print("B 未绑定终端 9999...:", code, data[:180])
    assert code == 202, "B 必须 202，实际 %d %s" % (code, data)
    # C：无 token 仍必须 401（鉴权没被拆）
    h = {"Content-Type":"image/jpeg", "Content-Length":str(len(JPEG))}
    code, data = post("/solve", h, JPEG)
    print("C 无 token:", code, data[:180])
    assert code == 401, "C 必须 401，实际 %d %s" % (code, data)
    srv.shutdown()
    print("v9.11 probe: 3/3 PASS（无终端也能解题，鉴权仍在）")

if __name__ == "__main__":
    main()

