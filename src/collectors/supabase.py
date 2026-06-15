"""
Supabase Collector — 从 Supabase 拉取《重新做人》游戏行为数据
数据维度：通关记录、结局分布、Boss 通过率、选项分布、重玩率
"""
from datetime import date, datetime, timedelta
from supabase import create_client, Client

import config


def _get_client() -> Client:
    """用 service_role key 连接（需要后端全量读权限）；fallback 到 anon key"""
    key = config.SUPABASE_SERVICE_ROLE_KEY or config.SUPABASE_ANON_KEY
    if not key:
        raise ValueError("Supabase key 缺失：请设置 SUPABASE_SERVICE_ROLE_KEY")
    return create_client(config.SUPABASE_URL, key)


# ============================================================
# Plays 表数据拉取
# ============================================================

def fetch_plays_for_date(target_date: date) -> list[dict]:
    """
    拉取指定日期的所有通关记录
    字段：id, client_id, nickname, playthrough, ending, final_tags,
          enterprise_match, human_remainder, created_at 等
    """
    supabase = _get_client()
    start_iso = f"{target_date.isoformat()}T00:00:00+08:00"
    end_iso = f"{target_date.isoformat()}T23:59:59+08:00"

    # Supabase Python SDK: 分页取，最多 1000 条
    all_rows = []
    page_size = 1000
    offset = 0
    while True:
        resp = (
            supabase.table("plays")
            .select("*")
            .gte("created_at", start_iso)
            .lte("created_at", end_iso)
            .order("created_at", desc=True)
            .range(offset, offset + page_size - 1)
            .execute()
        )
        rows = resp.data or []
        all_rows.extend(rows)
        if len(rows) < page_size:
            break
        offset += page_size

    return all_rows


def fetch_plays_date_range(start_date: date, end_date: date) -> list[dict]:
    """拉取日期范围内的所有通关记录（用于周趋势分析）"""
    supabase = _get_client()
    start_iso = f"{start_date.isoformat()}T00:00:00+08:00"
    end_iso = f"{end_date.isoformat()}T23:59:59+08:00"

    all_rows = []
    page_size = 1000
    offset = 0
    while True:
        resp = (
            supabase.table("plays")
            .select("id, client_id, playthrough, ending, final_tags, enterprise_match, human_remainder, created_at")
            .gte("created_at", start_iso)
            .lte("created_at", end_iso)
            .order("created_at", desc=True)
            .range(offset, offset + page_size - 1)
            .execute()
        )
        rows = resp.data or []
        all_rows.extend(rows)
        if len(rows) < page_size:
            break
        offset += page_size

    return all_rows


def fetch_historical_plays(days_back: int = 7) -> list[dict]:
    """拉取过去 N 天的通关记录"""
    end_date = date.today()
    start_date = end_date - timedelta(days=days_back)
    return fetch_plays_date_range(start_date, end_date)


# ============================================================
# 结构化输出（给上层 Metrics 用）
# ============================================================

def collect_daily_plays(target_date: date) -> dict:
    """
    采集单个日期的游戏行为数据，返回标准化 dict
    """
    rows = fetch_plays_for_date(target_date)

    if not rows:
        return {
            "date": target_date.isoformat(),
            "total_plays": 0,
            "unique_players": 0,
            "new_players": 0,
            "replay_players": 0,
            "replay_rate": 0,
            "ending_distribution": {},
            "avg_enterprise_match": None,
            "avg_human_remainder": None,
            "tags_distribution": {},
        }

    # 玩家维度
    unique_players = len(set(r.get("client_id") for r in rows))
    playthroughs = [r.get("playthrough", 1) for r in rows]

    # 新玩家 vs 重玩玩家（playthrough == 1 则是新人，或者说当日首次）
    # 注意：playthrough 是"该用户的第几次游玩"，不是"当日第几次"
    # 这里定义"新玩家"= playthrough == 1（首次游玩）
    new_player_count = sum(1 for p in playthroughs if p == 1)
    replay_player_count = unique_players - new_player_count

    # 结局分布
    ending_counts: dict[str, int] = {}
    for r in rows:
        ending = r.get("ending", "unknown")
        ending_counts[ending] = ending_counts.get(ending, 0) + 1

    # 通关率：有 ending 的记录 ÷ 总记录
    # 注意：这里"通关"定义为 ending 不为 null/unknown
    cleared = sum(1 for r in rows if r.get("ending") and r["ending"] not in ("unknown",))

    # enterprise_match / human_remainder 均值
    em_vals = [r["enterprise_match"] for r in rows if r.get("enterprise_match") is not None]
    hr_vals = [r["human_remainder"] for r in rows if r.get("human_remainder") is not None]

    # tags 分布
    tags_counts: dict[str, int] = {}
    for r in rows:
        tags = r.get("final_tags") or []
        for t in tags:
            tags_counts[t] = tags_counts.get(t, 0) + 1

    return {
        "date": target_date.isoformat(),
        "total_plays": len(rows),
        "unique_players": unique_players,
        "new_players": new_player_count,
        "replay_players": replay_player_count,
        "replay_rate": round(replay_player_count / unique_players, 3) if unique_players > 0 else 0,
        "clear_count": cleared,
        "clear_rate": round(cleared / len(rows), 3) if rows else 0,
        "ending_distribution": ending_counts,
        "avg_enterprise_match": round(sum(em_vals) / len(em_vals), 1) if em_vals else None,
        "avg_human_remainder": round(sum(hr_vals) / len(hr_vals), 1) if hr_vals else None,
        "tags_distribution": tags_counts,
    }
