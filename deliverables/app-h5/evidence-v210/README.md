# App V1.1 / APK 2.1.0（2026-11-29）

真机：vivo V2046A / 1578472099005SJ，2376x1080 横屏；APK versionCode=2、versionName=2.1.0，
`jianti-2.1.0-debug.apk` SHA256 `3ae0574da0048f2d2ac413d2aad4e84a3211c968420dce294644b70cf9ac686f`。

## 本版改动（对齐 PRD v5.17 / 1152）
1. **热点名改 `JianTi-3436`**（原 `JianTi-2864190752386419`）。证据 `02_softap_jianTi-3436.png`：
   连接热点页显示 `JianTi-3436`，说明两行「用手机连上这个热点，/ 连上后在手机上完成配网」，返回设置。
2. **设备ID 同步真号 `2040 0598 3277 3436`**（原假号 2864 1907 5238 6419），设置页与第16屏引导页两处一致；
   设备二维码载荷注释/无障碍标签同步为 `JianTi-2040059832773436`。证据 `01_settings_v210.png`。
3. **版本号 V1.0 → V1.1**（设置页与引导页两处），APK versionName 2.0.0 → 2.1.0（versionCode 1 → 2）。
4. 未改动：二维码页仍为「只留码＋关闭、无白底、关闭居中定宽」（`03_qr_only_code_close.png` 复验）；
   设置页网络两态、服务器两行互斥、第16屏网关弹窗手输自有 IP（v5.17 ①）均在位。

## 真机证据
- `01_settings_v210.png`：设置页——网络状态：网络已连接（不显 SSID/信号）、设备ID:2040 0598 3277 3436、
  版本号 V1.1、服务器连接官方/自有两行。
- `02_softap_jianTi-3436.png`：连接热点页——JianTi-3436、说明两行、返回设置。
- `03_qr_only_code_close.png`：设备二维码页——只有码＋关闭，底色黑码无白底。

## SHA256
- 2f176ec2eb1e1577f55b0e9eb79875265fdd1e0ea681127c7a711f24603171e1  01_settings_v210.png
- 2653decea197301e8eae02d1d390ed03f76837a62489cd088b1321e16882cfca  02_softap_jianTi-3436.png
- 50d903326206c1829a4b271d1f8eef6fad9fef3cf1611ca82b4328ad03bf2a00  03_qr_only_code_close.png
