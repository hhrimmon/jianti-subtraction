# App V1.1 / APK 2.1.0（2026-11-29，定稿）

真机：vivo V2046A / 1578472099005SJ，2376x1080 横屏；APK versionCode=2、versionName=2.1.0，
`jianti-2.1.0-debug.apk` SHA256 `a88bf25ddfe8d6adc872411e040877230660f16cc9cb5e7ead9f6bdce35474cb`
（2026-11-29 16:58 装机；此前报过的 3AE0574D 为未含去绑定的中间版，已作废）。

## 改动一：去掉强制绑定终端（浩爷令 1518/1519/1540 + PRD v5.18）
- 终端口 401：不再 `goTo(6)` 跳设置页逼绑定，统一按登录失效处理——清 token 回登录页重登。
- 40001（设备未绑定）：不再强制跳绑定页，只给「设备未授权，请重新登录后再试。」提示。
- 其余（上传、判题、轮询、解题卡）逻辑不变，登录后即可拍题解题。
- 服务端侧已由 DSH v9.11 删除 `_post_solve` 强制绑定校验（1527）；本次是手机 App 侧同步去掉。

## 改动二：对齐 PRD v5.17 手机侧（1152）
1. 热点名 `JianTi-3436`（原 `JianTi-2864190752386419`），连接热点页说明两行保留。
2. 设备ID 真号 `2040 0598 3277 3436`（原假号 2864 1907 5238 6419），设置页与第16屏引导页两处一致；
   二维码载荷注释/无障碍标签同步 `JianTi-2040059832773436`。
3. 版本号 V1.0 → V1.1；APK versionName 2.0.0 → 2.1.0（versionCode 1 → 2）。
4. 二维码页仍「只留码＋关闭、无白底、关闭居中定宽」；设置页网络两态；第16屏网关弹窗手输自有 IP 均在位。

## 真机证据
- `01_settings_v210.png`：设置页——网络状态两态、设备ID 2040 0598 3277 3436、版本号 V1.1、服务器两行。
- `02_softap_jianTi-3436.png`：连接热点页——JianTi-3436、说明两行、返回设置。
- `03_qr_only_code_close.png`：设备二维码页——只有码＋关闭，底色黑码无白底。
- `04_login_after_pmclear.png`：`pm clear` 后全新设备（未绑定）登录页，无预填。
- `05_processing_no_terminal_binding.png`：同一台全新未绑定设备，登录后自动续发，直接进第4屏处理页
  且五阶段全部完成——**无任何绑定拦截**，证明登录即可拍题。
- `06_fallback_when_model_unavailable.png`：模型侧故障时轮询超时回退取景器（非卡死）。

## 与本次「没答案」的关系（协查结论，已报 9080 / msg1547）
公网 `solve.mhq-ai.xyz:8000`：health 200、login 200、POST /solve（不带 X-Terminal-Id）202 收单
job-50120f19df0f，`stage=model`、`result_source=real`；约 170 秒后 `status=failed`、
`failure_reason=model_unavailable`、`questions=0`。即无答案是服务端模型不可用，不是 App / 绑定 / 上传。

## SHA256
- 2f176ec2eb1e1577f55b0e9eb79875265fdd1e0ea681127c7a711f24603171e1  01_settings_v210.png
- 2653decea197301e8eae02d1d390ed03f76837a62489cd088b1321e16882cfca  02_softap_jianTi-3436.png
- 50d903326206c1829a4b271d1f8eef6fad9fef3cf1611ca82b4328ad03bf2a00  03_qr_only_code_close.png
- fe3be2d7fdf980cea188cac8db4e3d6f064f4d807f7b77135af67afb22853a81  04_login_after_pmclear.png
- 4cc70ea11dae0cae95405976421d332eb0462f647c8518842f625f4a2100bba3  05_processing_no_terminal_binding.png
- 8488da870fc7b564ef3c0c80007fc3124739eb73af69c161bc7e71cc610e9891  06_fallback_when_model_unavailable.png
