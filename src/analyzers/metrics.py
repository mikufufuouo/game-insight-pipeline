"""
Metrics 引擎 — 对所有采集到的数据做指标计算
职责：把 Collector 的原始数据 → 结构化指标字典
不做异常判断（那是 Rule Engine 的事）
"""
from datetime import date, timedelta
from dataclasses import dataclass, field


@dataclass
class DailyMetrics:
    """单日核心指标"""
    date: str

    # ---- 网站流量（来自 Umami）----
    pv: int = 0
    uv: int = 0
    visits: int = 0
    avg_duration_sec: float = 0
    bounce_rate: float = 0

    # ---- 环比变化 ----
    pv_change_pct: float | None = None
    uv_change_pct: float | None = None
    avg_duration_change_pct: float | None = None
    bounce_rate_change_pct: float | None = None

    # ---- 游戏行为（来自 Supabase）----
    total_plays: int = 0
    unique_players: int = 0
    new_players: int = 0           # playthrough == 1
    replay_players: int = 0        # playthrough > 1
    replay_rate: float = 0         # replay_players / unique_players
    clear_count: int = 0           # 有结局的游玩次数
    clear_rate: float = 0          # 通关率
    avg_enterprise_match: float | None = None
    avg_human_remainder: float | None = None

    # 分布数据
    ending_distribution: dict[str, int] = field(default_factory=dict)
    tags_distribution: dict[str, int] = field(default_factory=dict)

    @property
    def avg_duration_display(self) -> str:
        """平均时长 → 人类可读"""
        if self.avg_duration_sec < 60:
            return f"{self.avg_duration_sec:.0f}s"
        m, s = divmod(self.avg_duration_sec, 60)
        return f"{int(m)}m{int(s):02d}s"


def compute_daily_metrics(
    target_date: date,
    umami_data: dict,
    plays_data: dict,
) -> DailyMetrics:
    """把两个 Collector 的原始数据合并成 DailyMetrics"""
    m = DailyMetrics(date=target_date.isoformat())

    # Umami
    m.pv = umami_data.get("pv", 0)
    m.uv = umami_data.get("uv", 0)
    m.visits = umami_data.get("visits", 0)
    m.avg_duration_sec = umami_data.get("avg_duration_sec", 0)
    m.bounce_rate = umami_data.get("bounce_rate", 0)
    m.pv_change_pct = umami_data.get("pv_change_pct")
    m.uv_change_pct = umami_data.get("uv_change_pct")
    m.avg_duration_change_pct = umami_data.get("avg_duration_change_pct")
    m.bounce_rate_change_pct = umami_data.get("bounce_rate_change_pct")

    # Supabase plays
    m.total_plays = plays_data.get("total_plays", 0)
    m.unique_players = plays_data.get("unique_players", 0)
    m.new_players = plays_data.get("new_players", 0)
    m.replay_players = plays_data.get("replay_players", 0)
    m.replay_rate = plays_data.get("replay_rate", 0)
    m.clear_count = plays_data.get("clear_count", 0)
    m.clear_rate = plays_data.get("clear_rate", 0)
    m.avg_enterprise_match = plays_data.get("avg_enterprise_match")
    m.avg_human_remainder = plays_data.get("avg_human_remainder")
    m.ending_distribution = plays_data.get("ending_distribution", {})
    m.tags_distribution = plays_data.get("tags_distribution", {})

    return m


def compute_weekly_trend(
    today_metrics: DailyMetrics,
    historical_plays: list[dict],
    days_back: int = 7,
) -> dict:
    """基于过去 N 天的 plays 数据计算周趋势"""
    end_date = date.today()
    start_date = end_date - timedelta(days=days_back)

    # 按日期分组
    daily_counts: dict[str, int] = {}
    daily_players: dict[str, set] = {}
    daily_clears: dict[str, int] = {}

    for r in historical_plays:
        created = r.get("created_at", "")
        if not created:
            continue
        day = created[:10]  # "2026-06-15"
        daily_counts[day] = daily_counts.get(day, 0) + 1
        if day not in daily_players:
            daily_players[day] = set()
        cid = r.get("client_id")
        if cid:
            daily_players[day].add(cid)
        if r.get("ending") and r["ending"] not in ("unknown",):
            daily_clears[day] = daily_clears.get(day, 0) + 1

    trend = []
    current = start_date
    while current <= end_date:
        day_str = current.isoformat()
        plays = daily_counts.get(day_str, 0)
        players = len(daily_players.get(day_str, set()))
        clears = daily_clears.get(day_str, 0)
        trend.append({
            "date": day_str,
            "plays": plays,
            "players": players,
            "clear_rate": round(clears / plays, 3) if plays > 0 else 0,
        })
        current += timedelta(days=1)

    return {
        "days": trend,
        "avg_daily_plays": round(sum(d["plays"] for d in trend) / len(trend), 1),
        "avg_daily_players": round(sum(d["players"] for d in trend) / len(trend), 1),
    }
