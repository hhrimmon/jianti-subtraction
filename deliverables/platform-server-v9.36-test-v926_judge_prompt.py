# -*- coding: utf-8 -*-
"""v9.26 探针：JUDGE_PROMPT 必须以 JSON 硬约束开头（防止网页版模型演成批改散文）。

背景（2026-12-01 复盘）：v9.25 端到端 8/9 通过，唯一失败的是正常判题——
模型看清了题目（原文识别出「3+4=? student: 空白」），但回了一整段批改散文：
「你好！我是小学数学批改老师。根据你提供的作业照片，批改结果如下：…」
根因是旧提示词把「你是小学数学批改老师」放在最前面，网页版千问顺着角色演，
JSON 约束被压过去。v9.26 把硬约束提到最前，并强调首尾字符。

本探针锁死四条不可回退的性质：
  1. 开头 30 字内必须出现「JSON」且出现「只输出」；
  2. 必须声明「第一个字符必须是 { 」「最后一个字符必须是 } 」；
  3. 必须保留浩爷定稿的内容规则：answered 判定、thinking 不泄露最终答案、
     禁套话、answer 只写过程；
  4. 结尾必须保留「没有可判的数学题 → {"results": []}」且「不要编造题目」。

运行：python tests/probe_v926_judge_prompt.py   （exit 0 = 通过）
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

FAILS = []


def ck(cond, name, extra=""):
    if cond:
        print("  PASS  %s" % name)
    else:
        print("  FAIL  %s %s" % (name, extra))
        FAILS.append(name)


def main():
    import judge

    p = judge.JUDGE_PROMPT
    head = p[:40]

    print("[1] 开头立 JSON 硬约束")
    ck("只输出" in head, "开头含「只输出」", repr(head))
    ck("JSON" in head, "开头含「JSON」", repr(head))
    ck("解释" in p[:120] and "markdown" in p[:120],
       "开头禁解释/禁代码块", repr(p[:120]))

    print("[2] 首尾字符约束")
    ck("第一个字符必须是 {" in p, "声明首个字符是 {")
    ck("最后一个字符必须是 }" in p, "声明末个字符是 }")

    print("[3] 内容规则未丢")
    ck("answered=true" in p and "answered=false" in p, "保留作答判定")
    ck("不判对错" in p, "保留未作答只给思路")
    ck("严禁在 thinking 里写出最终答案" in p, "保留 thinking 不泄露答案")
    ck("禁止套话" in p, "保留禁套话")
    ck("最终答案只能写在 answer" in p, "保留答案只在 answer")
    ck('"results"' in p, "保留 results 结构")
    ck('"thinking"' in p and '"answer"' in p, "保留 thinking/answer 字段")

    print("[4] 兜底口径")
    ck('{"results": []}' in p, "空题返回空 results")
    ck("不要编造题目" in p, "禁止编造题目")

    print("[5] 角色不再抢在最前")
    ck(not p.startswith("你是"), "开头不再是「你是…」", repr(p[:20]))
    # v9.26 直接把「你是小学数学批改老师」这句角色开场删掉了（网页版会顺着演成
    # 批改散文）；若将来有人加回来，必须排在 JSON 硬约束之后。
    idx = p.find("批改老师")
    ck(idx < 0 or idx > 40, "角色描述不抢在最前", "idx=%d" % idx)

    print("[6] 长度合理（提示词不能太短，否则网页版容易跑偏）")
    ck(len(p) >= 400, "提示词长度 >= 400", "len=%d" % len(p))

    print()
    if FAILS:
        print("FAILED %d 项: %s" % (len(FAILS), ", ".join(FAILS)))
        return 1
    print("ALL PASS (probe_v926_judge_prompt)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
