# 简题 App（手机端 H5）

手机 App 从零开发的第一版实现。界面逐屏照 v155 原型（`shouji-app-v155-full.html` / `app-v155.html`）复刻，交互、翻屏、弹窗、输入格式化与原型一致；数据层从原型的内置演示变量改成调用服务器接口，接口不通时如实提示、不伪造结果。

## 交付物

| 文件 | 说明 |
|---|---|
| `index.html` | 全部实现，单文件（HTML + CSS + JS），无外部依赖、无 CDN |
| `jianti-2.1.25-debug.apk` | 安卓 WebView 壳：沉浸式全屏（无状态栏/导航栏）、横屏、屏幕常亮，内置同一份 `index.html`；调试签名。versionCode 27 / versionName 2.1.25（每次重打包必须同时升 versionCode 与小版本号，否则安装提示「版本相同」）。2.1.25（#3473）：端侧轮询超时 120 秒改 180 秒（PRD v5.20 定稿），两处 `polled>=180`，让 >60s 长题等到 done 不撞 50401；错误码映射保持 #3416 目标（HTTP 504→424、50401→425、错误号统一显示新码）。基线取自 vivo 真机 2.1.24 内置 `assets/index.html`（见 SELFTEST）。2.1.13：登录态持久化到 `localStorage`（键 `jt2-auth-token`），杀掉重开不再要求重登，只有服务端 401 才回登录页；启动时后台拉 `/records`、`/applications` 遇管理密码门禁不再抢屏，门禁页跳转修正回「输入管理员密码」页；老机型 WebView 相机兜底——取景 3 秒无画面即提示「这台设备相机预览起不来，点快门改用系统相机拍」，快门经 `onShowFileChooser` 拉起系统相机。2.1.11：修拍题 token 失效被顶回登录后登录成功误进管理密码页——按登录意图区分，只有管理入口进的登录才回管理页，其余回 home；第4屏处理页按 v159 新增「取消」按钮，点击停轮询、作废旧 job 回取景器。原 A12 撤任务仍由离开处理页触发。2.1.10：`admin_password_required` 的 403 按管理密码门禁处理——不弹错误，直接弹六位管理密码框，验证后自动重试原请求；403「拒绝服务」只保留真正越权；登录页字段改「账号」「密码」，新增「记住账号和密码」（勾选后仅存本机 `jt2-login-remember`，下次自动填），用户不主动退出保持登录，只有服务端明确 token 失效才回登录页。2.1.9：App 报错码改 v2.0（13 码，文案 ≤10 字），过渡期 504 按 424 文案、50401 按 425 文案，错误号保留服务端原码；401 回登录页不弹错误；402 板子专用 App 不接。2.1.8：第8屏按 v157「预支成功」「发送成功」并去掉撤回；2.1.7：8 行截断、自动换行、thinking_segments 分段、has_answer=false 禁用。2026-11-17 修 `hideSystemBars()` 调用时机导致的 API 30+ 闪崩，V2046A 真机首启通过（见 SELFTEST 7.2） |
| `apk-shell/` | APK 壳源码：`src/com/jianti/app/MainActivity.java`、`AndroidManifest.xml`、`build.ps1`（重建脚本）。debug.keystore 为签名私钥，不入库 |
| `README.md` | 本文件 |
| `SELFTEST.md` | 自测记录（方法、结果、限制） |
| `manifest.sha256` | 每个交付文件的 SHA256 |

## 怎么跑

1. 直接用浏览器打开 `index.html` 可看界面与交互。
2. 要真正调接口，建议用静态服务器起本地 http（`file://` 打开时浏览器会拦跨域请求，接口一律失败）：
   ```
   npx serve .
   ```
3. 打开后先在设置（第 6 屏）里确认网关：默认官方地址 `solve.mhq-ai.xyz:8000`（界面不显示该地址），也可填自有 IP（端口 8000）。
4. 装 APK：`adb install -r jianti-2.1.25-debug.apk`。壳内已带 `assets/index.html`，不需要静态服务器；打开即横屏全屏、无状态栏、屏幕不熄灭。壳已开 `allowUniversalAccessFromFileURLs`，`file://` 页面可直接请求 http 网关。

## APK 壳重建

源码在 `apk-shell/`。在 Windows + PowerShell 下：

1. 装 JDK 17、Android SDK（`build-tools\34.0.0` 与 `platforms\android-34`）。
2. 用环境变量 `JT2_JDK`（JDK 根目录）、`JT2_SDK`（SDK 根目录）指到本机路径；不设则用脚本里的默认路径。
3. 在 `apk-shell/` 目录运行 `.\build.ps1`：脚本把上一级 `index.html` 打进 `assets/`，编辑 `MainActivity.java`、d8 生成 dex、`aapt2 link → zipalign → apksigner` 签名，输出 `apk-shell/jianti-2.1.25-debug.apk` 并同步到上一级交付目录。`debug.keystore` 不入库，首次运行自动生成（`CN=Android Debug`，仅调试签名）。每次重打包前先升 `AndroidManifest.xml` 的 versionCode 和 versionName 小版本。
4. 已验证：从交付源码重建出的 `classes.dex` 与内嵌 `assets/index.html` 同交付 APK 逐字节一致；APK 整体 SHA 因调试 keystore 每次新建而不同，属预期。

## 接口对接

- 基地址：默认官方 `solve.mhq-ai.xyz:8000`；自有地址在设置屏填写后生效并持久化到 `localStorage`（键 `jt2-server-address`），重开 App 继续连同一台服务器；切官方会清掉该地址。仅存地址，不存 token/口令。
- 统一信封 `{code,message,data}`，程序只判 `code`；`message` 仅用于展示。服务端骨架实际口径是 `{"error":{"code","message"}}` 报错、成功时直接返回数据对象，`request()` 对两种口径都做归一：先取 `error.code/message`，成功响应无 `code` 也按成功取数据，不把骨架的成功响应当失败。
- 鉴权：登录/注册成功后把 token 存 `localStorage`（键 `jt2-auth-token`），杀掉重开自动恢复登录态；退出登录或服务端返回 401 时清除。勾选「记住账号和密码」时另把账号与登录密码保存到本机 `localStorage`（键 `jt2-login-remember`）用于下次自动填；后端密钥不落盘。
- 幂等：扣卡、预支、申请、审批每次操作运行时用 `crypto.randomUUID()` 生成 `Idempotency-Key`；拍题按**照片内容哈希**复用同一个 key，同一张照片重发不会重复建 job。
- 请求超时 8 秒；超时或连不上统一提示，停留在当前屏，不自动重试。429 读 `Retry-After`，提示用户等 N 秒后手动按快门重试，不自动循环。
- 设备号：按文档 16 位纯数字，第 1 位是类型码（1 嵌入式 / 2 安卓 / 3 苹果 / 4 鸿蒙 / 0 其他），后 15 位由本机种子稳定哈希得到，存 `localStorage` 的种子只为保证同一台机号不变，不存任何 token。
- 待批申请（B2）每 30 秒轮询一次，有单就弹消息条；没登录时不发请求。

已接端点（路径按 `平台接口-20261116.md`）：

| 组 | 端点 | 用途 |
|---|---|---|
| A1 | `POST /solve` | 拍题上传（raw JPEG，`X-Terminal-Id` + Bearer + Idempotency-Key） |
| A2 | `GET /solve/{job_id}` | 轮询进度，1 秒 × 最多 180 次（2.1.25 由 60 次/120 秒延长到 180 秒），按 `stage_index` 点亮五阶段 |
| A3 | `POST /cards/check` | 查余额/解锁态 |
| A4 | `POST /cards/deduct` | 扣 1 张取答案 |
| A5 | `POST /cards/advance` | 预支 1 张 |
| A6 | `POST /applications` | 发申请（成功后停在领取页只显示“发送成功”，不设撤回） |
| A7 | `POST /applications/{id}/withdraw` | 撤回申请（接口保留；App 不接撤回入口） |
| A8/A10 | `GET /config/server`、`GET /config/environment` | 服务器配置、温度/MEMO |
| A9 | `GET /usage?range=7d\|30d\|90d` | 官方模型用量（`items[model,calls,cost]`、`total_cost`） |
| A12 | `POST /solve/{job_id}/cancel` | 处理页没出结果就离开时撤掉本次任务（不弹窗、不提示）；v159 新增「取消」按钮同样走此端点，点后停轮询、作废旧 job 回取景器 |
| A13 | `POST /solve/{job_id}/skip` | 已实现方法 `api.solveSkip`，但 v155 原型没有「跳过」入口，界面不调用 |
| B1–B13 | applications / terminals / models / config / records / cards rules | 管理端各屏 |
| B14–B20 | `/auth/*`、`/family*` | 登录注册、管理密码、家庭组 |
| C3 | `POST /models/mcp/login` | 登录 MCP |

失败分支按接口文档处理：管理口 401 回登录屏；终端 401 回设置屏，`40101` 提示“登录已失效”、未绑定提示“设备未绑定”，`40001` 也跳设置屏提示绑定；`failed/recognition_failed` 回取景器提示重拍，`no_question` 提示“这张里没有题目”；轮询超时回 home；余额 0 转领取页；已解锁直接进结果页；413 连续两次提示“照片太大，请靠近一点拍”；429 按 `Retry-After` 提示手动重试。

## 本轮（P0/P1/P2）已改

- 审批按 B1 传 `grant_type`（按张 `cards` / 按倍 `times`）+ `grant_value`，张数 1–9、倍率 1–3；余额以服务端 `balance` 为准。
- 改密码按 B19（`POST /auth/passwords`）分别传 `type:'login'|'admin'`；重置管理密码验证码 purpose 用 `reset_admin_password`；MCP 登录字段 `captcha_code`，去掉无对应的验证码按钮。
- 服务器配置保存 `server_mode:'custom'`；拍题先判绑定码（`JianTi-` + 16 位），扫到只绑定不解题。
- 余额、每日张数、预支倍率、已预支、家庭组 ID、家庭组成员、三组统计、用量全部取服务端；拿不到显示 `---`，不再写死 5/5，也不按本地计数顶。
- 官方模型列表按 B8 `items` + `active_model_id` 渲染，选中调 B9；用量按 A9 五个官方模型名映射，缺项 `---`。
- 家庭组管理员判定：登录/注册成功时缓存服务端返回的 `role`／`member_no`，进家庭组优先按 `role`（管理员/admin）判，没有 `role` 就用 `member_no` 与 `GET /family` 的 `admin_member_no` 比对；`GET /family` 顶层不给 `role`／`member_no`，不再在顶层猜，也不会恒判非管理员。
- 手动绑定成功、扫绑定码成功后都刷新终端列表；拍题没选照片时提示重拍，不再拿 96×96 假图顶上去发网关。
- 预支上限在没拿到 `advance_limit`／每日张数时不做本地判断，交给服务端 A5 裁决；`loadCardRules()` 无 token 时不发 B13。
- 信封归一：兼容接口文档 `{code,message,data}` 与服务端骨架 `{"error":{...}}`／成功直接返回数据两种口径（见上「接口对接」）。
- 注册：注册响应不带 token 时自动用同一手机号/密码补一次登录再进管理口，避免注册后立刻 401。
- 登录/注册成功后立刻按服务端刷新卡余额（A3）与待批申请（B2），home 的「今日剩余」不再停在 `---`；进卡管理同时拉 B11 使用记录（7 日）。
- 修掉 A1 成功后残留的 `resetSolve()` 调用（该函数不存在，`.then` 抛 `ReferenceError` 被当接口错误吞掉，导致停在取景器、不进处理屏也不轮询）。
- 提示浮条 `#finderFeedback` 从第 3 屏移到 `.viewport` 下的固定层（与 `#pinToast` 同级、在 `.track` 之上），取景器提示与第 5 屏解题卡解锁的失败提示都可见；此前它挂在第 3 屏内，第 5 屏调用时浮条虽显示却被轨道裁到屏外，用户看不到。
- 本地联调补跑手动绑定终端（B4）与拍题 A1/A2：真实 JPEG 上传 202、轮询到服务端 `failed` 时回取景器并显示已定文案，不伪造成功。
- 修信封归一的误伤：只有 HTTP 非 2xx 时顶层 `error` 才算错误信封；2xx 的失败 job 视图本身带 `error`（`no_question`/`model_not_connected` 等），现在按 `status` + `failure_reason` 走已定文案（如「这张里没有题目」「判题服务暂时接不通」），不再把服务端长句直接弹给用户。
- 沉浸式全屏 + 屏幕常亮（H5 侧兜底）：`viewport-fit=cover` + `theme-color:#000` + `apple-mobile-web-app-status-bar-style:black-translucent`；首次点按申请 `requestFullscreen({navigationUI:'hide'})`；`navigator.wakeLock.request('screen')` 申请常亮，页面可见性恢复时重新申请。壳内由安卓壳设沉浸式与 `FLAG_KEEP_SCREEN_ON` 为主，H5 侧不额外加顶部安全区留白，避免再出一条状态栏缝。

## 演示值说明（非验收依据）

以下数值是原型走流程用的演示值，接口返回真实值后覆盖：

- 思路页预置题目文本（未拍照时的视觉占位，真实题目来自 A2 `questions`）
- 充值档位 ¥10/30/50/100（按 v155 原型保留；接口文档无对应端点，按钮只提示“未接入”）

按裁决：预支倍率默认 **0**（原型的 1 是演示值），每日张数默认 5。解题卡余额、每日张数、已预支、公式结果在拿到 A3 之前一律显示 `---`，不显示 5/5。

不编数字：温度读不到显示 `---°C`，MEMO 读不到显示 `---`，服务器连不上时状态如实显示“服务器未连接”（连通后变“服务器已连接”）。锁屏 MEMO 从 `/lockscreen` 读取：服务端返回 `memos` 数组时 App 存成队列，每 8 秒轮换一条、空了再取，同时保留单条 `memo` 兼容；队列只初始化一次，不重复刷接口刷掉当前显示。服务端 `test_mode` 且未接真模型时，判题结果会带 `mock`/`result_source=mock` 标记，App 显示“测试模拟数据，非真实判题结果”，不把 mock 答案冒充照片对应的真实答案。家庭组成员、已绑定终端、使用记录、用量、官方模型余额一律取服务端实数；没有数据就留空或显示 `---`／`¥--`，不用演示手机号、演示设备号或演示用量顶。官方模型余额与充值在接口文档里没有对应端点，充值按钮只提示“未接入”，不在本地加钱。

## 已知限制

- 本版是 H5 实现 + 安卓 WebView 壳：拍照走浏览器 `capture` 能力，不是原生相机封装；壳只做全屏沉浸、常亮、相机权限转发，未做原生相机/扫码。
- 状态栏隐藏与屏幕常亮由壳保证（沉浸式 sticky + `FLAG_KEEP_SCREEN_ON`）；H5 侧另加 Wake Lock 与首次点按全屏兜底，WebView 下 Wake Lock 可能不可用，以壳为准。壳已在 V2046A 真机验证（无状态栏、横屏、常亮、各屏完整不裁底），详见 SELFTEST 7。
- 设置屏 SSID/信号为预留字段：服务端 v5 不下发 `ssid`/`signal`，APK 壳无 WifiManager 桥，当前恒显示 `---`；有源才显示，真实 SSID 需另开原生上报（见 SELFTEST 7.3）。
- 扫码绑定用 `getUserMedia` + `BarcodeDetector` 实读二维码：浏览器不支持 `BarcodeDetector`（如部分 iOS）时提示改用「输入设备号」，不生成演示码。
- 接口只按文档接通并做了降级。本轮已用本地网关（v4 包，127.0.0.1:8000）跑通注册→管理密码→四管理屏→手动绑定终端→拍题上传/轮询的真实联调；官方服务器在本机出站被挡（`solve.mhq-ai.xyz:8000` 连不上），线上环境未联调。
- 拍题链路（A1/A2）已跑通到服务端返回 `failed`：本机网关未配 `QWEN_API_KEY`，判题成功态（题目/思路/结果）未接真实模型；本版未内置任何 token。

## 安全

不包含任何 token、密码、密钥、后端密钥或管理口令；不改服务器端代码与线上配置。按用户勾选保存的账号与登录密码只写本机 `localStorage`（键 `jt2-login-remember`）用于自动填，不保存 token；取消勾选或注册新账号时删除。
