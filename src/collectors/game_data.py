"""
《重新做人》游戏数据映射 — 把 Umami 事件名映射为人类可读的选项内容
来源：src/data/boss_questions.json, src/data/mentor_questions.json
"""

# === 已知设计变更（供 LLM 上下文参考，避免误报异常）===
DESIGN_NOTES = {
    "share_removed": "v0.14 起截图/分享按钮全砍，替换为一行动态提示文案。「分享次数=0」是预期行为，不是异常——不要建议加分享功能。",
    "round_complete_multi": "每个回合完成都触发一次 round_complete 事件（~10 次/局），加上 boss_round_complete 和 mentor_round_complete。所以 round_complete 总数 >> Supabase 总局数是正常的，不代表埋点 bug。",
    "supabase_only_completed": "Supabase plays 表只记录通关完成的游戏（submitPlay 在 SummaryScreen 调用），中途退出的游戏不会写入 Supabase。所以 Umami game_started > Supabase plays 是预期的，代表存在未完成的游戏会话。",
}

# Boss R9: "你还有什么想问我们的吗？"
BOSS_R9_OPTIONS = {
    "boss_r9_opt_1": "公司的晋升机制是什么？",
    "boss_r9_opt_2": "加班严重吗？",
    "boss_r9_opt_3": "我会开心吗？",
    "boss_r9_opt_4": "不问了，我需要这份工作。",
}

# Boss R10: "你是谁？"
BOSS_R10_OPTIONS = {
    "boss_r10_id_A": "努力适配岗位的天选打工人",
    "boss_r10_id_B": "想要工作也关心自己的正常人",
    "boss_r10_id_C": "更在意自己的自由人",
    "boss_r10_id_D": "很需要一份工作的人",
}

# 导师 Q5: "「成长」意味着什么？"
MENTOR_Q5_OPTIONS = {
    "mentor_q5_growth_meaning_opt_1": "更高薪资",
    "mentor_q5_growth_meaning_opt_2": "更强能力",
    "mentor_q5_growth_meaning_opt_3": "更稳定情绪",
    "mentor_q5_growth_meaning_opt_4": "不知道，但大家都在成长",
}

# 导师 Q6: "AI 替代后你希望剩下什么？"
MENTOR_Q6_OPTIONS = {
    "mentor_q6_ai_replace_opt_1": "判断力",
    "mentor_q6_ai_replace_opt_2": "创造力",
    "mentor_q6_ai_replace_opt_3": "情绪",
    "mentor_q6_ai_replace_opt_4": "能继续找到工作",
}


def resolve_option_label(event_name: str) -> str:
    """
    把 Umami 事件名解析成人类可读的选项内容
    例如: "boss_r9_opt_4" → "不问了，我需要这份工作。"
    如果找不到映射，返回原始事件名
    """
    mappings = [
        BOSS_R9_OPTIONS,
        BOSS_R10_OPTIONS,
        MENTOR_Q5_OPTIONS,
        MENTOR_Q6_OPTIONS,
    ]
    for m in mappings:
        if event_name in m:
            return m[event_name]
    return event_name


def resolve_distribution(raw_dist: dict[str, int]) -> dict[str, int]:
    """
    把 {event_name: count} 映射为 {human_label: count}
    """
    resolved: dict[str, int] = {}
    for key, count in raw_dist.items():
        label = resolve_option_label(key)
        # 合并相同标签（不太会发生，但做个防御）
        resolved[label] = resolved.get(label, 0) + count
    return resolved
