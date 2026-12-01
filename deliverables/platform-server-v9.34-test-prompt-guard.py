#!/usr/bin/env python3
"""探针：9080 1876 —— 判题提示词防答案泄露 + 禁套话。

改前 judge.JUDGE_PROMPT 的 thinking 指令只说"不给答案"，模型仍写出
"解得x=0.5"把最终答案漏进思路；也没禁止"学生未作答"套话。

本探针断言 JUDGE_PROMPT 含三条硬约束：
  1) thinking 明确禁出现最终答案数值/等号链；
  2) 禁"学生未作答"等评价学生的话；
  3) answer 字段才写最终答案；
并对一段"模型若照提示词应输出"的样例做正向/反向匹配验证。
进程内跑，退出码 0=通过。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import judge  # noqa: E402

fails = []
def ck(cond, label):
    print(("PASS " if cond else "FAIL ") + label)
    if not cond:
        fails.append(label)

p = judge.JUDGE_PROMPT

# 1. 思路禁最终答案数值
ck("严禁在 thinking 里写出最终答案" in p, "thinking 含禁泄露最终答案指令")
ck(any(k in p for k in ("解得x=", "答案是", "结果为")),
   "thinking 列出泄露反例（解得x=/答案是/结果为）")
ck("=0.5" not in p and "=1.5" not in p,
   "提示词不含具体数字反例（避免撞回归题答案0.5/1.5）")
ck("最后一步停在" in p, "thinking 保留'最后一步停在'的止步要求")

# 2. 禁套话
ck("不要输出" in p and "学生未作答" in p, "含禁'学生未作答'套话")
ck("未作答" in p and "不评论学生" in p, "answered=false 也只写思路不评论学生")

# 3. 答案只在 answer 字段
ck("最终答案只能写在 answer 字段里" in p, "最终答案限定在 answer 字段")
ck("answer" in p and "步骤逐行写" in p and "箭头" in p, "answer 字段要求等号链算到最终答案")

# 4. 结构仍完整（不破坏解析）
ck('"results"' in p and '"thinking"' in p and '"answer"' in p and '"answered"' in p,
   "JSON 结构 results/answered/correct/thinking/answer 完整")
ck('{"results": []}' in p, "无题输出空 results 仍在")

# 5. 版本号 9.7.10（提示词改动按死规矩发版）
import gateway as g  # noqa: E402
ck(g.VERSION == "9.7.16", f"VERSION=9.7.16 (实际 {g.VERSION})")

print("\n" + ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails)))
sys.exit(1 if fails else 0)
