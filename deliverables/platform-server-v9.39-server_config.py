"""server_config.py — 服务端配置常量（平台服务器端 v1，Python 3 标准库 only）.

相对探针骨架的改动（手册 v2 §2.3、§6.1，接口文档）：
- 预支倍率默认值 1 -> 0（定稿，2026-11-16；原型 1 只是演示值）。
- 五阶段名按接口文档 A2 的已定口径：uploading／gateway／model／nlp／
  delivering（骨架的 upload／deliver 已改名）。
- 轮询约定：1 秒一次、最多 180 秒、超时 50401（浩爷 2026-12-01 令 A：120→180，
  60 秒太短，冷启动 model 段 81 秒会误报「服务暂不可用」；接口 A2）。
- 限流数值仍是骨架自定占位（通用 120／分钟、/solve 每终端 10／分钟），
  见 ASSUMPTIONS.md V1-A12；定稿值未定，不悄悄定死。
演示值（原型里的 12345678、演示余额、充值档位等）一律不在这里出现。
"""
from __future__ import annotations

# ---- 网关 ----
GATEWAY_PORT = 8000
GATEWAY_HOST = "127.0.0.1"  # 默认只绑本机；部署时由启动参数改，不改代码

# 官方服务器地址：PRD 5.1，写死，板上不显示。
OFFICIAL_SERVER_HOST = "solve.mhq-ai.xyz"
OFFICIAL_SERVER_URL = "https://solve.mhq-ai.xyz"

# ---- /solve 上传 ----
MAX_UPLOAD_BYTES = 8 * 1024 * 1024  # 8MB，2026-11-08 由 2MB 改到 8MB
JPEG_MAGIC = b"\xff\xd8\xff"

# ---- 解题卡（PRD 第 4 章）----
DAILY_CARDS_DEFAULT = 5
DAILY_CARDS_MAX = 9
ADVANCE_RATIO_DEFAULT = 0   # 定稿默认 0（手册 §2.3；骨架取原型值 1 已改）
ADVANCE_RATIO_MAX = 3
ADVANCE_PER_TIME = 1        # 预支每次 1 张

# ---- 账号 / 家庭组 / 管理密码 ----
FAMILY_ID_LENGTH = 8        # 8 位纯数字，服务端生成，终身不变
ADMIN_PASSWORD_LENGTH = 6   # 6 位数字
INVITE_CODE_LENGTH = 6      # 6 位邀请码

# ---- 设备 ID（PRD 5.3）----
DEVICE_ID_LENGTH = 16       # 1 位类型码 + 15 位设备号，纯数字
# 类型码：1 嵌入式、2 安卓、3 苹果、4 鸿蒙、0 其他/未知，5-9 预留
DEVICE_TYPE_NAMES = {
    "0": "其他/未知", "1": "嵌入式", "2": "安卓", "3": "苹果", "4": "鸿蒙",
    "5": "预留", "6": "预留", "7": "预留", "8": "预留", "9": "预留",
}

# ---- 模型管理（PRD 3.8）：官方 5 个模型，JT Lite 2.0 默认 ----
OFFICIAL_MODELS = [
    {"id": "jt-lite-2.0", "name": "JT Lite 2.0", "default": True},
    {"id": "deepseek-v4.1-flash", "name": "DeepSeek-V4.1-Flash", "default": False},
    {"id": "qwen-3.8", "name": "Qwen 3.8", "default": False},
    {"id": "doubao-seed-2.1-turbo", "name": "豆包 Seed-2.1-Turbo", "default": False},
    {"id": "kimi-k3.1-pro", "name": "Kimi-K3.1-Pro", "default": False},
]
DEFAULT_MODEL_ID = "jt-lite-2.0"

# ---- 处理五阶段（接口 A2 已定口径）----
SOLVE_STAGES = ["uploading", "gateway", "model", "nlp", "delivering"]
SOLVE_STAGE_NAMES = {
    "uploading": "上传", "gateway": "网关", "model": "大模型",
    "nlp": "NLP", "delivering": "下发",
}
POLL_INTERVAL_SECONDS = 1    # 终端轮询间隔 1 秒一次
POLL_TIMEOUT_SECONDS = 180   # 最多 180 秒（浩爷 2026-12-01 令 A：120→180，桥单次判题 76–130 秒，120 秒会误杀），超时按 50401 处理（客户端判定）
POLL_TIMEOUT_CODE = "50401"

# ---- v9.18 思路分段下发（9080 id=1640/1655：按长度截断分段，每段≈4-5题显示量）----
# 43 生产 53 题实测：thinking 长度 p50=82 / p90=157 / max=234 字，3 题 job 合计
# 中位 260 / 最长 365 字。字面“4-5 题”无样本支撑，按上报 NYX 的推荐口径取
# 每屏约 200 字（≈4-5 题的显示量）作阈值；口径要变只改这一行。
# 分段只作为新增字段 thinking_segments 下发，原 thinking 原样保留，老客户端不受影响。
THINKING_SEGMENT_MAX_CHARS = 200

# ---- v9.14 数字错误码（浩爷 2026-11-29：死在哪要让 APP/板子一眼看到码）----
# 原则：沿用 HTTP  familiar 码段，APP/板子直接显示 error.code_num 即可定位，
# 不再把一切笼统报成「服务暂不可用」。同步层已用 401/403/413/415/429；
# 下面是异步 job 失败（GET /solve/{id} 的 error.code_num）和链路各段。
JOB_ERROR_CODES = {
    # 同步 HTTP 层（同步返回 error.code_num）
    "unauthorized": 401,          # 缺/失效 Bearer token
    "forbidden": 403,             # 越权
    "rate_limited": 429,          # 请求过频
    "payload_too_large": 413,     # 图片超 8MB
    "empty_image": 400,           # 空图
    "unsupported_media_type": 415,  # 非 JPEG / Content-Type 错
    "idempotency_key_missing": 400,
    # 异步 job 层（失败 job 的 error.code_num，供 APP/板子显示）
    "model_not_connected": 503,   # 模型未接通
    "model_unavailable": 503,     # 模型连不上/超时
    "model_http_error": 502,      # 模型返回 HTTP 错误
    "model_timeout": 504,         # 模型超时
    "model_bad_response": 502,    # 模型返回无法解析
    "judge_failed": 500,          # 判题其他失败
    "no_question": 422,           # 图中无可判题
    "recognition_failed": 422,
    "process_interrupted": 500,   # 进程中断/僵尸 job
    "cancelled": 499,             # 用户取消
}
# 各阶段中文名（供 APP 拼「XX 段失败」提示），与 SOLVE_STAGES 对应
STAGE_ERROR_CODES = {
    "uploading": 400, "gateway": 500, "model": 502,
    "nlp": 422, "delivering": 500,
}

# ---- v9.25 v2.0 业务错误码（浩爷 2026-12-01 定稿，9080 id=2032/2034）----
# 来源：云盘「简题错误码对照表-v2.0.md」。用户只看「业务码 + ≤10 字解释」。
# 分层口径（v9.25 起）：
#   HTTP 状态码      照旧按 REST 语义（401/400/402/403/413/429…），便于抓包排查；
#   error.code_num   放 v2.0 业务码，APP/板子只显示这个号；
#   error.code       放服务端内部细分码（如 model_bad_response），供排查定位。
# 要改口径只改这张表，业务代码里不许写死数字（v9.14 的教训）。
# JOB_ERROR_CODES 保留为历史内部码表（探针与旧客户端兼容用），新代码一律走 v2_code()。
V2_ERROR_CODES = {
    # 401-410 网关段
    "unauthorized": 401,              # 401 弹登录界面（仅 APP 有登录态，不报错）
    "terminal_not_bound": 402,        # 402 请绑定APP（只对板子）
    "forbidden": 403,                 # 403 拒绝服务（越权/非管理员/管理密码未验）
    "admin_password_required": 403,
    "not_admin": 403,
    "gateway_unavailable": 404,       # 404 网关修复中（8000 不接活儿）
    "route_not_found": 404,
    "not_found": 404,                 # 未知路由：网关不认这个接口，对用户=不接活儿
    # 410-420 网络 / 上传段
    "network_error": 411,             # 411 网络不通
    "empty_image": 412,               # 412 上传照片失败
    "idempotency_key_missing": 412,
    "payload_too_large": 413,         # 413 图片太大请重拍
    "unsupported_media_type": 414,    # 414 图片格式不对
    # 421-430 大模型段
    "model_not_connected": 421,       # 421 大模型未连接
    "model_unavailable": 421,
    "model_bad_response": 422,        # 422 大模型处理异常
    "model_http_error": 422,
    "no_question": 422,
    "recognition_failed": 422,
    "judge_failed": 423,              # 423 判题失败请重试
    "process_interrupted": 423,
    "job_not_found": 423,
    "application_not_found": 423,
    "job_not_cancellable": 423,
    "model_timeout": 424,             # 424 大模型响应超时（原 504）
    "poll_timeout": 425,              # 425 网关连接超时（原 50401，客户端判）
    "rate_limited": 429,              # 429 大模型限流
    # 431-440 终端段
    "capture_failed": 431,            # 431 拍照失败请重试
    # 状态（不是错误）
    "cancelled": 499,                 # 499 已取消
}
# 客户端轮询超时：线上仍发旧码 50401（TRA v2.1.6 / COD v190 已按它判定），
# 同时新增 code_num=425 供新版端侧直接显示，两码并存一段时间。
POLL_TIMEOUT_CODE_V2 = 425


# 用户可见文案（9080 id=2486 NYX 贴的权威 v2.0 码表，浩爷定：错误码 + 一句 ≤10 字）
# 端侧直接显示 display；服务端 message 仍保留细分原因，供排查，不直接给用户看。
V2_ERROR_MESSAGES = {
    401: "请先登录",
    402: "请绑定APP",
    403: "拒绝服务",
    404: "简题无法提供服务",
    411: "网络不通",
    412: "上传照片失败",
    413: "图片太大，请重拍",
    414: "图片格式不对",
    421: "大模型未连接",
    422: "大模型处理异常",
    423: "判题失败，请重试",
    424: "大模型超时请重试",   # 9080 id=2528 NYX 定：原文 11 字，砍成 9 字
    425: "网关连接超时，请重试",
    429: "解题通道切换中，请稍后",  # 9080 id=3271 NYX 定：与端侧3241新文案一致
    431: "拍照失败，请重试",
    499: "已取消",
}


def v2_message(code_num: int, fallback: str = "服务暂不可用") -> str:
    """按 v2.0 码取用户可见文案（≤10 字）。表外码回 fallback。"""
    return V2_ERROR_MESSAGES.get(int(code_num), fallback)


def v2_code(code, fallback=None):
    """内部细分码 → v2.0 业务码。表外的码回落到 fallback（默认 500）。

    服务端内部错误（配置写错、参数非法等）不在 v2.0 表内，仍回旧口径，
    这些属于客户端 bug / 运维问题，不该占用用户可见的业务码段。
    """
    try:
        hit = V2_ERROR_CODES.get(code)
    except TypeError:
        hit = None
    if hit is not None:
        return hit
    return 500 if fallback is None else fallback

# ---- 限流（骨架自定占位，见 ASSUMPTIONS.md V1-A12）----
RATE_LIMIT_GENERAL_PER_MIN = 120   # 每 IP 每分钟通用上限
RATE_LIMIT_SOLVE_PER_MIN = 10      # 每终端每分钟 /solve 上限
RATE_LIMIT_WINDOW_SECONDS = 60

# ---- 温度 / MEMO：无数据时的返回值，绝不编数字 ----
TEMPERATURE_UNKNOWN = "---°C"
MEMO_EMPTY = ""

# ---- 测试模式（v6，Nyx 498/500；开关见 gateway.py TEST_MODE）----
# 环境变量 JIANTI_TEST_MODE=1 才开，默认关。开时：格式合法的 16 位设备号
# 按已绑定处理、无真 Key 的 /solve 走模拟模型；关时绑定 403 与
# model_not_connected 503 与 v5 一字不差。开关只影响测试行为。
TEST_MODE_ENV_VAR = "JIANTI_TEST_MODE"
TEST_MODE_DEFAULT = False

# ---- 其它 v1 自定上限（见 ASSUMPTIONS.md）----
GRANT_COUNT_MAX = 9        # 按张批准的单次上限（由每日张数最大 9 推导）
GRANT_RATIO_MAX = 3        # 按倍批准的倍率上限（与预支倍率同口径）
MEMO_MAX_LENGTH = 200      # MEMO 一句话最长 200 字
INVITE_TEXT_DOWNLOAD_URL = ""  # 邀请话里的下载地址：原型占位地址，未定；v1 留空，不编
