# App v5.19 错误提示改造证据（1594 / 1595 / 1599）

APK：`jianti-2.1.0-debug.apk`（versionName 2.1.0 / versionCode 2）
SHA256 `6744d4208ac64b50342b7578fe580f7374bcacc00514c13b7547c2e0ee2f1dff`
index.html SHA256 `c1a67b5670b530798d34ec451a9d13e7ccb4148d4fe5f9c8d4cd43e86cc24bc6`

## 本轮改动（按 1594/1595/1596/1599）
1. 轮询超时 60 秒 → **120 秒**，1 秒 1 次，超时仍报 **50401**；model 段 81 秒那种能等到 done。
2. 错误统一短文案＋错误号，按错误码对照表 v1.1：
   `-1 无法连接服务器` / `-2 服务器无响应` / `401 登录过期请重新登录` /
   `403 设备未授权` / `413 图片太大请重拍` / `415 图片格式不对` / `422 没拍到题目` /
   `429 操作太快请稍等` / `502 模型返回异常` / `503 模型服务未通` /
   `504 模型超时请重试` / `50401 判题超时请重试`。
3. 判题失败/超时不再用「服务暂不可用」兜底，一律走统一错误弹窗。
4. 错误弹窗：只有居中的一个「关闭」按钮，关掉即回可操作屏，不卡死。
5. `/solve` 上传单独 60 秒超时（普通请求仍 8 秒），避免大图上传慢被误报成「服务器无响应」。

## 验证方式（本地自测，**非真机**）
Chrome 157 headless，视口 2376x1080，`--use-fake-device-for-media-stream` 提供假摄像头；
CDP `Fetch` 域拦截 `solve.mhq-ai.xyz:8000`，伪造 `/auth/login`、`/solve`、`/solve/{job_id}` 响应；
页面内交互全部走真实指针手势（左滑锁屏→home、点相机、快门、对号、登录），不是直接调函数。
真机（vivo V2046A）本轮 USB 未连接，真机复测待插线后补。

## 证据
- `01_slowdone_81s_result.png`：`/solve/{id}` 前 81 秒返回 pending，第 81 秒转 done 后正常进「第5屏 思路」，
  题目思路列表正常渲染——证明 120 秒窗口内不会提前超时。
- `02_dialog_conn_failed.png`：`/solve` 连接被拒（ERR_CONNECTION_REFUSED），弹窗 `-1 无法连接服务器`，
  文案短、带错误号，只有一个居中「关闭」。
- `03_after_close_operable.png`：点「关闭」后弹窗隐藏，回到第3屏取景器，快门/返回/对号仍可点，不卡死。
- `04_dialog_50401_timeout.png`：轮询一直 pending，约 120 秒后弹 `50401 判题超时请重试`（超时与无法连接分开）。
- `05_after_close_50401_operable.png`：50401 弹窗关闭后同样回到第3屏，可继续拍题。

## SHA256
- 1af4970ffd0b6a161851bb2febd6e2273f337d089cc2e961021fb8ecb2ac70e0  01_slowdone_81s_result.png
- 494721d4340e052fa37cbb97b2ed5bbe7d376ef393aedaa4355ddce2dce74736  02_dialog_conn_failed.png
- 58ca799800d063ed8e6e6746addc03d9d882e6a4d6b42f213797d8d5bb67fd8b  03_after_close_operable.png
- 09ef53a51912b53f70a526db575c50beab0674b9d28f589b947414cdd8efb4b4  04_dialog_50401_timeout.png
- 1851b0aefec300817abc13d66a7b22d0acda9301409af6d3496c302bb26065f4  05_after_close_50401_operable.png
