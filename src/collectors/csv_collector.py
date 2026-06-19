"""
CSV Collector — 从 Umami 手动导出的 CSV 文件中解析网站分析和游戏事件数据
替代 Umami API（用户未开会员，无 API 权限）

数据源：
  - website_event.csv  → 页面访问（PV/UV/设备/地区/来源）
  - event_data.csv     → 游戏自定义事件（Boss选项/导师选项/成就/分享等）
"""
import csv
import os
from datetime import date, datetime, timedelta
from collections import defaultdict
from pathlib import Path


def _parse_csv(path: str | Path) -> list[dict]:
    """读取 CSV 文件，返回 dict 列表"""
    rows = []
    with open(path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append(row)
    return rows


def _parse_created_at(ts_str: str) -> str:
    """将 CSV 中的 created_at 转为日期字符串 YYYY-MM-DD"""
    if not ts_str:
        return ""
    # 格式: "2026-06-11 03:21:38"
    return ts_str[:10]


def _filter_by_date(rows: list[dict], target_date: date, ts_field: str = "created_at") -> list[dict]:
    """过滤出指定日期的行"""
    day_str = target_date.isoformat()
    return [r for r in rows if _parse_created_at(r.get(ts_field, "")) == day_str]


# ============================================================
# website_event.csv → Web 分析数据
# ============================================================

def _parse_web_events(data_dir: str | Path) -> list[dict]:
    """解析 website_event.csv"""
    path = Path(data_dir) / "website_event.csv"
    if not path.exists():
        raise FileNotFoundError(f"未找到 website_event.csv: {path}")
    return _parse_csv(path)


# 非重新做人页面——鼠鼠快跑等其他游戏、非游戏页面的 PV 污染
_NON_CHONGXIN_URL_PREFIXES = [
    "/shushu/",
    "/html/17862010/",   # 鼠鼠快跑 itch.io
]

def _is_chongxin_page(row: dict) -> bool:
    """判断一个 PV 行是否属于重新做人页面"""
    url = row.get("url_path", "").strip()
    for prefix in _NON_CHONGXIN_URL_PREFIXES:
        if url.startswith(prefix):
            return False
    return True


def collect_web_daily(data_dir: str | Path, target_date: date) -> dict:
    """
    从 website_event.csv 提取单日 Web 分析数据（仅重新做人页面）
    返回与 umami.collect_daily_umami 相同结构的 dict
    """
    all_rows = _parse_web_events(data_dir)
    # 过滤非重新做人页面（鼠鼠快跑等）
    all_rows = [r for r in all_rows if _is_chongxin_page(r)]
    today_rows = _filter_by_date(all_rows, target_date)

    if not today_rows:
        return {
            "date": target_date.isoformat(),
            "pv": 0, "uv": 0, "visits": 0,
            "avg_duration_sec": 0, "bounce_rate": 0,
            "pv_change_pct": None, "uv_change_pct": None,
            "avg_duration_change_pct": None, "bounce_rate_change_pct": None,
        }

    # PV = 总行数
    pv = len(today_rows)

    # UV = 独立 distinct_id（如果为空则回退到 session_id）
    distinct_ids = set()
    session_ids = set()
    for r in today_rows:
        did = r.get("distinct_id", "").strip()
        sid = r.get("session_id", "").strip()
        # distinct_id 在未登录 Umami Cloud 时可能为空，优先用它，否则用 session_id
        if did:
            distinct_ids.add(did)
        if sid:
            session_ids.add(sid)

    # UV: 优先 distinct_id，为空则用 session_id 作为访客代理
    uv = len(distinct_ids) if distinct_ids else len(session_ids)
    visits = len(session_ids)

    # 跳出率：只有一个 pageview 的 session 占比
    session_pv_count: dict[str, int] = defaultdict(int)
    for r in today_rows:
        sid = r.get("session_id", "").strip()
        if sid:
            session_pv_count[sid] += 1
    bounces = sum(1 for cnt in session_pv_count.values() if cnt <= 1)
    bounce_rate = bounces / len(session_pv_count) if session_pv_count else 0

    # 平均时长：CSV 不带 duration 字段，用 session 内时间跨度估算
    session_times: dict[str, list[datetime]] = defaultdict(list)
    for r in today_rows:
        sid = r.get("session_id", "").strip()
        ts_str = r.get("created_at", "").strip()
        if sid and ts_str:
            try:
                session_times[sid].append(datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S"))
            except ValueError:
                pass

    total_duration = 0.0
    sessions_with_duration = 0
    for sid, timestamps in session_times.items():
        if len(timestamps) >= 2:
            timestamps.sort()
            duration = (timestamps[-1] - timestamps[0]).total_seconds()
            total_duration += duration
            sessions_with_duration += 1

    avg_duration = total_duration / sessions_with_duration if sessions_with_duration > 0 else 0

    # 昨天环比
    yesterday = target_date - timedelta(days=1)
    yesterday_rows = _filter_by_date(all_rows, yesterday)
    yesterday_pv = len(yesterday_rows)
    yesterday_dids = set(r.get("distinct_id", "").strip() for r in yesterday_rows if r.get("distinct_id", "").strip())
    yesterday_sids = set(r.get("session_id", "").strip() for r in yesterday_rows if r.get("session_id", "").strip())
    yesterday_uv = len(yesterday_dids) if yesterday_dids else len(yesterday_sids)

    def _change_pct(curr, prev):
        if prev == 0:
            return None
        return round((curr - prev) / prev * 100, 1)

    # 昨天时长
    yesterday_session_times: dict[str, list[datetime]] = defaultdict(list)
    for r in yesterday_rows:
        sid = r.get("session_id", "").strip()
        ts_str = r.get("created_at", "").strip()
        if sid and ts_str:
            try:
                yesterday_session_times[sid].append(datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S"))
            except ValueError:
                pass
    yesterday_total_dur = 0.0
    yesterday_sess_with_dur = 0
    for sid, timestamps in yesterday_session_times.items():
        if len(timestamps) >= 2:
            timestamps.sort()
            yesterday_total_dur += (timestamps[-1] - timestamps[0]).total_seconds()
            yesterday_sess_with_dur += 1
    yesterday_avg_dur = yesterday_total_dur / yesterday_sess_with_dur if yesterday_sess_with_dur > 0 else 0

    return {
        "date": target_date.isoformat(),
        "pv": pv,
        "pv_change_pct": _change_pct(pv, yesterday_pv),
        "uv": uv,
        "uv_change_pct": _change_pct(uv, yesterday_uv),
        "visits": visits,
        "avg_duration_sec": round(avg_duration, 1),
        "avg_duration_change_pct": _change_pct(avg_duration, yesterday_avg_dur),
        "bounce_rate": round(bounce_rate, 3),
        "bounce_rate_change_pct": None,  # 昨天跳出率需额外计算，暂时留空
    }


# ============================================================
# event_data.csv → 游戏事件分析（补充 Supabase 没有的细粒度数据）
# ============================================================

def _parse_game_events(data_dir: str | Path) -> list[dict]:
    """解析 event_data.csv"""
    path = Path(data_dir) / "event_data.csv"
    if not path.exists():
        raise FileNotFoundError(f"未找到 event_data.csv: {path}")
    return _parse_csv(path)


def collect_game_events_daily(data_dir: str | Path, target_date: date) -> dict:
    """
    从 event_data.csv 提取单日游戏事件分析
    返回：
      - boss_r9_option_distribution: Boss R9 四个选项各被选了多少次
      - boss_r10_identity_distribution: Boss R10 身份选择分布
      - mentor_q5_distribution, mentor_q6_distribution
      - achievement_count: 解锁成就次数
      - restart_count, share_count: 重开/分享次数
      - game_started_count: 游戏开始次数（作为 DAU 参考）
      - round_complete_count: 通关次数
    """
    all_rows = _parse_game_events(data_dir)
    today_rows = _filter_by_date(all_rows, target_date)

    if not today_rows:
        return {
            "date": target_date.isoformat(),
            "game_started_count": 0,
            "round_complete_count": 0,
            "boss_r9_option_distribution": {},
            "boss_r10_identity_distribution": {},
            "mentor_q5_distribution": {},
            "mentor_q6_distribution": {},
            "achievement_count": 0,
            "restart_count": 0,
            "share_count": 0,
            "unique_players_umami": 0,
        }

    # 按 event_name 分类
    event_counts: dict[str, int] = defaultdict(int)
    event_data_map: dict[str, list[dict]] = defaultdict(list)
    distinct_ids = set()
    for r in today_rows:
        ename = r.get("event_name", "").strip()
        event_counts[ename] += 1
        event_data_map[ename].append(r)
        did = r.get("session_id", "").strip()  # Umami 没有 client_id，用 session_id 近似
        if did:
            distinct_ids.add(did)

    def _option_dist(event_name: str, option_prefix: str) -> dict[str, int]:
        """统计某个事件下各选项的分布"""
        dist: dict[str, int] = defaultdict(int)
        for r in event_data_map.get(event_name, []):
            key = r.get("data_key", "").strip()
            if key.startswith(option_prefix):
                val = r.get("string_value", "").strip()
                if val:
                    dist[val] += 1
        return dict(dist)

    def _option_dist_from_events(event_names: list[str]) -> dict[str, int]:
        """从以选项名作为 event_name 的事件中统计分布"""
        dist: dict[str, int] = defaultdict(int)
        for ename in event_names:
            dist[ename] = event_counts.get(ename, 0)
        return dict(dist)

    # Boss R9 选项分布（boss_r9_opt_1 ~ boss_r9_opt_4）
    boss_r9 = _option_dist_from_events([
        "boss_r9_opt_1", "boss_r9_opt_2", "boss_r9_opt_3", "boss_r9_opt_4"
    ])

    # Boss R10 身份分布（boss_r10_id_A ~ boss_r10_id_D）
    boss_r10 = _option_dist_from_events([
        "boss_r10_id_A", "boss_r10_id_B", "boss_r10_id_C", "boss_r10_id_D"
    ])

    # 导师选项分布
    mentor_q5 = _option_dist_from_events([
        "mentor_q5_growth_meaning_opt_1", "mentor_q5_growth_meaning_opt_2",
        "mentor_q5_growth_meaning_opt_3", "mentor_q5_growth_meaning_opt_4",
    ])
    mentor_q6 = _option_dist_from_events([
        "mentor_q6_ai_replace_opt_1", "mentor_q6_ai_replace_opt_2",
        "mentor_q6_ai_replace_opt_3", "mentor_q6_ai_replace_opt_4",
    ])

    # 映射为人类可读选项
    from src.collectors.game_data import resolve_distribution

    return {
        "date": target_date.isoformat(),
        "game_started_count": event_counts.get("game_started", 0),
        "round_complete_count": event_counts.get("round_complete", 0),
        "boss_battle_count": event_counts.get("boss_battle_resolved", 0),
        "mentor_battle_count": event_counts.get("mentor_round_complete", 0),
        "boss_r9_option_distribution": resolve_distribution(boss_r9),
        "boss_r10_identity_distribution": resolve_distribution(boss_r10),
        "mentor_q5_distribution": resolve_distribution(mentor_q5),
        "mentor_q6_distribution": resolve_distribution(mentor_q6),
        "achievement_count": event_counts.get("achievement_unlocked", 0),
        "restart_count": event_counts.get("restart_clicked", 0),
        "share_count": event_counts.get("share_clicked", 0),
        "resume_deleted_count": event_counts.get("resume_card_deleted", 0),
        "unique_players_umami": len(distinct_ids),
    }
