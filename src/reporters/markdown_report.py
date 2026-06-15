"""
Reporter — 日报文件输出
职责：将生成的 Markdown 内容写入 data/reports/ 目录
"""
from datetime import date
from pathlib import Path

import config


def save_report(content: str, report_date: date) -> Path:
    """
    保存日报到 data/reports/{date}.md
    返回保存路径
    """
    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{report_date.isoformat()}.md"
    filepath = config.REPORTS_DIR / filename
    filepath.write_text(content, encoding="utf-8")
    return filepath


def save_report_raw(content: str, report_date: date, suffix: str = "") -> Path:
    """
    保存不通过 LLM 的原始数据报告（纯数据，无分析）
    用于 LLM 不可用时的降级方案
    """
    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    stem = f"{report_date.isoformat()}{suffix}"
    filepath = config.REPORTS_DIR / f"{stem}.md"
    filepath.write_text(content, encoding="utf-8")
    return filepath


def build_raw_report(
    metrics,
    anomalies: list,
    weekly_trend: dict | None = None,
    game_events: dict | None = None,
) -> str:
    """
    降级方案：不用 LLM，纯代码生成一份基础数据日报
    包含核心指标 + 异常列表，不含原因假设和建议
    """
    m = metrics

    def _change_str(val):
        if val is None:
            return "—"
        arrow = "↑" if val > 0 else "↓" if val < 0 else "→"
        return f"{arrow} {abs(val):.1f}%"

    # 时长显示（session funnel 中位数）
    dur_sec = m.avg_duration_sec
    dur_display = f"{int(dur_sec // 60)}m{int(dur_sec % 60):02d}s" if dur_sec >= 60 else f"{dur_sec:.0f}s"

    lines = [
        f"# 📊 重新做人 · 日报 {m.date}",
        "",
        "> ⚠️ 自动生成（无 LLM 分析）— 仅包含基础指标和异常检测",
        "",
        "## 一、核心指标",
        "",
        "| 指标 | 今日 | 说明 |",
        "|------|------|------|",
        f"| PV | {m.pv} | 页面浏览总量 |",
        f"| UV（独立访客）| {m.uv} | Supabase 独立玩家（跨天去重）|",
        f"| 平均时长 | {dur_display} | 中位数（first_round→summary）|",
        f"| 跳出率 | {m.bounce_rate:.1%} | 点开就退 / 总游戏开始 |",
        "",
        "### 游戏漏斗（Session 级）",
        "",
        "| 指标 | 数值 | 说明 |",
        "|------|------|------|",
        f"| 游戏开始 | {m.visits} 次 | game_started 事件数 |",
        f"| 完成 | {m.total_plays} 次 | summary_reached 事件数 |",
        f"| 完成率 | {m.clear_rate:.1%} | summary / game_started |",
        f"| 重玩率 | {m.replay_rate:.1%} | restart_clicked / summary |",
        f"| 独立玩家 (Supabase) | {m.unique_players} 人 | 跨天去重 |",
        f"| 新玩家 / 重玩 | {m.new_players} / {m.replay_players} | playthrough=1 / >1 |",
        "",
        "## 二、异常检测",
        "",
    ]

    if anomalies:
        for a in anomalies:
            lines.append(f"- [{a.level.value.upper()}] **{a.metric}**: {a.description}")
        lines.append("")
    else:
        lines.extend(["今日未检测到显著异常。", ""])

    lines.extend([
        "## 三、结局 / 标签分布",
        "",
    ])

    if m.ending_distribution:
        lines.append("**结局分布：**")
        for k, v in sorted(m.ending_distribution.items(), key=lambda x: x[1], reverse=True):
            lines.append(f"- {k}: {v}次")
        lines.append("")

    if m.tags_distribution:
        lines.append("**标签分布 (Top 5)：**")
        top5 = sorted(m.tags_distribution.items(), key=lambda x: x[1], reverse=True)[:5]
        for k, v in top5:
            lines.append(f"- #{k}: {v}")
        lines.append("")

    # 游戏内事件（Umami 埋点）
    if game_events and game_events.get("game_started_count", 0) > 0:
        ge = game_events
        lines.extend([
            "## 四、游戏内事件（Umami 埋点）",
            "",
            f"- 游戏开始: {ge.get('game_started_count', 0)}次",
            f"- 通关完成: {ge.get('round_complete_count', 0)}次",
            f"- Boss 战完成: {ge.get('boss_battle_count', 0)}次",
            f"- 导师战完成: {ge.get('mentor_battle_count', 0)}次",
            f"- 成就解锁: {ge.get('achievement_count', 0)}次",
            f"- 重开次数: {ge.get('restart_count', 0)}次",
            f"- 分享次数: {ge.get('share_count', 0)}次",
            "",
        ])
        if ge.get("boss_r9_option_distribution"):
            lines.append("**Boss R9 选项分布：**")
            for k, v in sorted(ge["boss_r9_option_distribution"].items(), key=lambda x: x[1], reverse=True):
                lines.append(f"- {k}: {v}次")
            lines.append("")
        if ge.get("boss_r10_identity_distribution"):
            lines.append("**Boss R10 身份选择分布：**")
            for k, v in sorted(ge["boss_r10_identity_distribution"].items(), key=lambda x: x[1], reverse=True):
                lines.append(f"- {k}: {v}次")
            lines.append("")

    section_num = 5
    if weekly_trend and weekly_trend.get("days"):
        lines.extend([
            f"## {_section_label(section_num, game_events)}过去7天趋势",
            "",
            "| 日期 | 游玩次数 | 独立玩家 | 通关率 |",
            "|------|----------|----------|--------|",
        ])
        for d in weekly_trend["days"]:
            lines.append(f"| {d['date'][5:]} | {d['plays']} | {d['players']} | {d['clear_rate']:.0%} |")
        lines.append("")

    return "\n".join(lines)


def _section_label(base_num: int, game_events: dict | None) -> str:
    """给章节编号，因为游戏事件章节是可选的"""
    return ""
