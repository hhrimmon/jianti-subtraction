# App 2.1.6 图1思路页 / 图2结果页排版（1624）

APK：`jianti-2.1.6-debug.apk`（versionName 2.1.6 / versionCode 8）
SHA256 `6d974b6b162764403a5b05681a6d7ffdcc7aacf9de4ab6a1007b9fc58848f521`
index.html SHA256 `cce08093c5a28fe41d839b40f37a4f85f3a0863ff70fedaa9b5f87ae6498906e`

## 图1 思路页
1. 去掉「无对错 · 只给思路」整行（HTML 删除，不再占行）。
2. 有对错时并进标题行：`共N题第M题 · 思路 · 对` / `· 错`；无对错时标题只到「思路」。
3. 思路文字区最多 8 行，超出截断（`.idea-main` max-height 89.6dvh + overflow hidden）。

## 图2 结果页
1. 解题过程不再 `nowrap`，改 `pre-wrap + word-break`，长公式正常换行、不挤一行。
2. 答案区同样 `pre-wrap + word-break`，保留模型原文换行。
3. 与思路页共用 8 行上限，超出截断。

## 待解决 1（没答案别扣卡）
- App 侧已加判断：服务端在题目里给 `has_answer:false`（或 `answer_available:false` /
  `can_answer:false`）时，解题卡按钮显示「无答案」并禁用，点击也不发扣卡请求。
- **依赖 DSH 在 job 视图 questions[] 里补 `has_answer` 字段**；字段没到之前 App 无法预判，
  仍会扣卡后在结果页显示兜底「这道题模型没给出答案，请重拍完整题目再试。」。
- 兼容字段：`has_answer` / `answer_available` / `can_answer`，任一为 false 即禁用。

## 真机验证（vivo V2046A，2026-11-29 22:40 装机 2.1.6）
- `01_device_idea_no_verdict.png`：思路页标题「共1题第2题 · 思路」，没有「无对错·只给思路」行。
- `02_device_result_layout.png`：结果页显示兜底文案，排版正常、无挤压；8 行上限生效。

## SHA256
- ac391cb5890ca47fe2988bad319c331a24cb8f54005b6feb85295e05f28cee0b  01_device_idea_no_verdict.png
- c4eb51ab11c9171bb79800b6252e45517c9fd63faa51e6dfaf330ec46f362974  02_device_result_layout.png
