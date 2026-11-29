# App 2.1.5 错误码表 v1.2 落地 + 真机验证（1618）

APK：`jianti-2.1.5-debug.apk`（versionName 2.1.5 / versionCode 7）
SHA256 `848931479e511b5901089a0b1e2370280e7b1f2221f7c7f81fdc63f60ec73901`
index.html SHA256 `666849d473f9e67add2885e06ee53a4e0794f1816f211b79cf109bcfce328bd1`

## 按对照表 v1.2 改了什么（手机侧）
1. 文案统一为「短文案（错误号）」：没收到图片（400）/ 登录过期，请重新登录（401）/
   无权限（403，手机侧）/ 图片太大，请重拍（413）/ 图片格式不对（415）/
   没拍到题目（422）/ 识别失败，请重拍（422）/ 操作太快，请稍等（429）/ 已取消（499）/
   判题异常，请重试（500）/ 服务端重启，请重试（500）/ 模型返回异常（502）/
   模型服务出错（502）/ 模型服务未通（503）/ 模型超时，请重试（504）/
   判题超时，请重试（50401）/ 无法连接服务器（-1）/ 服务器无响应（-2）。
2. 弹窗规范：标题＝短文案，内容＝错误号，按钮只有一个居中的「关闭」且不满宽；关掉即回可操作。
3. 失败原因映射：`no_question / recognition_failed / model_unavailable / model_timeout /
   model_http_error / model_bad_response / cancelled / server_restart / process_interrupted`，
   并兼容服务端 `error_code_num`。
4. 轮询容错：单次轮询超时从 8 秒放宽到 20 秒；单次超时不再判死，连续 3 次无响应才报
   「服务器无响应（-2）」，否则继续轮询到 120 秒（符合「model 段 81 秒那种要能等到 done」）。
5. 结果页空答案兜底：模型只给思路没给答案时显示「这道题模型没给出答案，请重拍完整题目再试。」，
   不再白屏。
6. 499 为用户主动取消场景，App 侧不弹窗打扰；若服务端返回 499 则显示「已取消（499）」。

## 真机验证（vivo V2046A，2026-11-29 22:33 装机 2.1.5）
`device_version.txt`：versionCode=7 / versionName=2.1.5 / lastUpdateTime=2026-11-29 22:33:28。

- `01_device_idea_e2e.png`：真实拍题→上传→网关→大模型→NLP→下发，约 110 秒慢响应仍等到思路
  （2.1.5 轮询容错生效，不再被单次 8 秒误杀）。
- `02_device_answer_fallback.png`：扣卡进结果页，模型只给思路未给答案，页面显示兜底文案，不是白屏。
- `03_device_dialog_conn_v12.png`：断网后拍题，弹窗「无法连接服务器 / -1」（标题＋错误号，居中关闭）。
- `04_device_after_close_v12.png`：点「关闭」回取景器，快门/返回/对号可点，不卡死。
- `05_device_answer_real_212.png`：2.1.2 装机时的完整答案页（电费题：280 度、140 元），
  证明端到端能正常出答案；02 是题目本身不完整导致模型没给答案，不是 App 渲染问题。

## 备注
- 桥已由 DSH 修复：公网 `/health` version 9.7.2、`model_connected=true`、无降级 warning，
  真机判题已通。
- 版本规矩：每次重打包同时升 `versionCode` 与 `versionName` 小版本（本轮 2.1.2/vc4 →
  2.1.3/vc5 → 2.1.4/vc6 → 2.1.5/vc7），避免安装时提示「已安装相同版本」。

## SHA256
- b3e9e7bff15efe545e045ac33885f1031cf34f9d0415c915a700dab555a5f7bc  01_device_idea_e2e.png
- dd82e57d0746e57991c43dd486b927425380abf3eec1bc4702ffacf06f14cb0f  02_device_answer_fallback.png
- 9ea07ea0cd3c946f25c5373fb79ef7bfcf40731fe7509e2fec99afff87fc4546  03_device_dialog_conn_v12.png
- 4cd985e215dada9368d596dc717dd241929e8c94eccbd4f4097c553d37f8a2fd  04_device_after_close_v12.png
- d50cb0badafa50726b8cad773d5ffbc61f7605267d215a052153e9f9b724ec87  05_device_answer_real_212.png
