"""
数据聚合器 — 支持按时间范围（周/版本）聚合多日数据
解决单日样本量不足的问题
"""
from datetime import date, datetime, timedelta
from collections import defaultdict

from src.collectors import supabase, csv_collector
from src.analyzers.metrics import compute_daily_metrics, compute_weekly_trend, DailyMetrics
from src.analyzers.anomaly_detector import detect_anomalies
from src.analyzers.session_funnel import analyze_session_funnel
import config


def get_week_range(target_date: date | None = None) -> tuple[date, date]:
    """返回 target_date 所在周的周一到周日"""
    d = target_date or date.today()
    monday = d - timedelta(days=d.weekday())  # weekday: 0=Mon
    sunday = monday + timedelta(days=6)
    return monday, sunday


def get_version_range(target_date: date | None = None) -> tuple[str, date, date]:
    """
    返回 target_date 所在版本的 (name, start, end)
    end 为 None 时用 target_date 替代
    """
    d = target_date or date.today()
    d_str = d.isoformat()
    for v in config.VERSION_TIMELINE:
        start = datetime.strptime(v["start"], "%Y-%m-%d").date()
        end_str = v.get("end")
        if end_str is None:
            end = d  # 当前版本，截止到今天
        else:
            end = datetime.strptime(end_str, "%Y-%m-%d").date()
        if start <= d <= end:
            return v["name"], start, end
    # fallback: 最近一周
    monday, sunday = get_week_range(d)
    return f"未分类 ({d.isoformat()})", monday, sunday


def aggregate_daily_data(
    start_date: date, end_date: date, csv_dir: str | None = None
) -> dict:
    """
    聚合 [start_date, end_date] 区间的所有数据
    返回:
      - daily_metrics: list[DailyMetrics]
      - totals: 聚合总数（PV/UV/plays/clears）
      - daily_game_events: list[dict]
      - version_note: str
    """
    csv_dir = csv_dir or config.UMAMI_CSV_DATA_DIR

    daily_metrics_list: list[DailyMetrics] = []
    daily_game_events_list: list[dict] = []

    current = start_date
    while current <= end_date:
        # CSV web data
        try:
            umami_data = csv_collector.collect_web_daily(csv_dir, current)
        except Exception:
            umami_data = {
                "date": current.isoformat(), "pv": 0, "uv": 0, "visits": 0,
                "avg_duration_sec": 0, "bounce_rate": 0,
            }

        # Supabase game data
        plays_data = supabase.collect_daily_plays(current)

        # Game events (CSV)
        try:
            game_events = csv_collector.collect_game_events_daily(csv_dir, current)
        except Exception:
            game_events = {}

        metrics = compute_daily_metrics(current, umami_data, plays_data)
        daily_metrics_list.append(metrics)
        daily_game_events_list.append(game_events)

        current += timedelta(days=1)

    # === Session 漏斗分析（修正完成率/重玩率/时长）===
    funnel = analyze_session_funnel(
        csv_dir,
        start_date=start_date.isoformat(),
        end_date=end_date.isoformat(),
    )

    # 用 Supabase 全量查询获得跨天去重的玩家数
    all_plays_range = supabase.fetch_plays_date_range(start_date, end_date)
    all_client_ids = set(r.get("client_id") for r in all_plays_range if r.get("client_id"))
    all_playthroughs = [r.get("playthrough", 1) for r in all_plays_range]

    total_plays = len(all_plays_range)
    total_clears = sum(1 for r in all_plays_range if r.get("ending") and r["ending"] not in ("unknown",))
    unique_players = len(all_client_ids)
    new_player_count = sum(1 for p in all_playthroughs if p == 1)
    replay_player_count = unique_players - new_player_count

    # 企业匹配度 / 人性残余（来自 Supabase）
    em_vals = [r["enterprise_match"] for r in all_plays_range if r.get("enterprise_match") is not None]
    hr_vals = [r["human_remainder"] for r in all_plays_range if r.get("human_remainder") is not None]

    # 聚合 totals（网站数据仍从每日累加）
    total_pv = sum(m.pv for m in daily_metrics_list)
    total_uv = unique_players

    # 合并结局分布
    merged_endings: dict[str, int] = defaultdict(int)
    for m in daily_metrics_list:
        for ending, count in m.ending_distribution.items():
            merged_endings[ending] += count

    # 合并标签分布
    merged_tags: dict[str, int] = defaultdict(int)
    for m in daily_metrics_list:
        for tag, count in m.tags_distribution.items():
            merged_tags[tag] += count

    # 合并游戏事件
    merged_events: dict[str, int] = defaultdict(int)
    merged_r9: dict[str, int] = defaultdict(int)
    merged_r10: dict[str, int] = defaultdict(int)
    merged_q5: dict[str, int] = defaultdict(int)
    merged_q6: dict[str, int] = defaultdict(int)
    for ge in daily_game_events_list:
        for k in ["game_started_count", "round_complete_count", "boss_battle_count",
                   "mentor_battle_count", "achievement_count", "restart_count",
                   "share_count", "resume_deleted_count"]:
            merged_events[k] += ge.get(k, 0)
        for k, v in (ge.get("boss_r9_option_distribution") or {}).items():
            merged_r9[k] += v
        for k, v in (ge.get("boss_r10_identity_distribution") or {}).items():
            merged_r10[k] += v
        for k, v in (ge.get("mentor_q5_distribution") or {}).items():
            merged_q5[k] += v
        for k, v in (ge.get("mentor_q6_distribution") or {}).items():
            merged_q6[k] += v

    days_with_data = sum(1 for m in daily_metrics_list if m.total_plays > 0)
    total_days = len(daily_metrics_list)

    # 总计平均时长（加权）
    total_duration = sum(m.avg_duration_sec * m.visits for m in daily_metrics_list if m.visits > 0)
    total_visits = sum(m.visits for m in daily_metrics_list)
    avg_duration = total_duration / total_visits if total_visits > 0 else 0

    # 构建一个"聚合 DailyMetrics"（兼容现有接口）
    # 完成率/重玩率/时长 使用 session funnel 修正值
    aggregated = DailyMetrics(
        date=f"{start_date.isoformat()} ~ {end_date.isoformat()}",
        pv=total_pv,
        uv=total_uv,
        visits=funnel["total_game_starts"],  # visits 改为 game_start 数（更有意义）
        avg_duration_sec=funnel["avg_duration_sec_median"],  # 中位数！不是均值
        bounce_rate=funnel["bounce_rate"],  # bounce = 点开就退的 session 比例
        total_plays=funnel["completed_sessions"],  # 完成 session 数
        unique_players=unique_players,
        new_players=new_player_count,
        replay_players=replay_player_count,
        replay_rate=funnel["replay_rate"],  # restart_clicked / summary_reached
        clear_count=funnel["completed_sessions"],
        clear_rate=funnel["completion_rate"],  # summary_reached / game_started
        avg_enterprise_match=round(sum(em_vals) / len(em_vals), 1) if em_vals else None,
        avg_human_remainder=round(sum(hr_vals) / len(hr_vals), 1) if hr_vals else None,
        ending_distribution=dict(merged_endings),
        tags_distribution=dict(merged_tags),
    )

    aggregated_game_events = {
        "date": aggregated.date,
        "game_started_count": merged_events.get("game_started_count", 0),
        "round_complete_count": merged_events.get("round_complete_count", 0),
        "boss_battle_count": merged_events.get("boss_battle_count", 0),
        "mentor_battle_count": merged_events.get("mentor_battle_count", 0),
        "achievement_count": merged_events.get("achievement_count", 0),
        "restart_count": merged_events.get("restart_count", 0),
        "share_count": merged_events.get("share_count", 0),
        "resume_deleted_count": merged_events.get("resume_deleted_count", 0),
        "boss_r9_option_distribution": dict(merged_r9),
        "boss_r10_identity_distribution": dict(merged_r10),
        "mentor_q5_distribution": dict(merged_q5),
        "mentor_q6_distribution": dict(merged_q6),
    }

    return {
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "days_with_data": days_with_data,
        "total_days": total_days,
        "aggregated_metrics": aggregated,
        "aggregated_game_events": aggregated_game_events,
        "daily_metrics": daily_metrics_list,
        "daily_game_events": daily_game_events_list,
        "session_funnel": funnel,  # 新增：session 级漏斗数据
    }
