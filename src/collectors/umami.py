"""
Umami Collector — 从 Umami Cloud API 拉取网站分析数据
数据维度：PV / UV / 平均时长 / 跳出率 / 新老访客
"""
import httpx
from datetime import date, datetime, timedelta
from typing import Any

import config


def _get_headers() -> dict[str, str]:
    """获取 Umami API 认证 header。优先用 API_TOKEN，其次用 username/password 登录拿 token。"""
    if config.UMAMI_API_TOKEN:
        return {"Authorization": f"Bearer {config.UMAMI_API_TOKEN}"}
    # 如果只有 username/password，需要先 login
    raise ValueError("Umami 认证凭据缺失：请设置 UMAMI_API_TOKEN 或 UMAMI_USERNAME + UMAMI_PASSWORD")


def _login() -> str:
    """用 username/password 换取 API token"""
    resp = httpx.post(
        f"{config.UMAMI_BASE_URL}/api/auth/login",
        json={"username": config.UMAMI_USERNAME, "password": config.UMAMI_PASSWORD},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()["token"]


async def _request(endpoint: str, params: dict | None = None) -> Any:
    """通用请求封装"""
    headers = _get_headers()
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.get(
            f"{config.UMAMI_BASE_URL}{endpoint}",
            headers=headers,
            params=params,
        )
        resp.raise_for_status()
        return resp.json()


# ============================================================
# 数据拉取
# ============================================================

async def fetch_website_stats(start_at: date, end_at: date) -> dict:
    """
    拉取网站在 [start_at, end_at] 区间的总体 stats
    返回格式示例：
    {
      "pageviews": { "value": 1234, "change": 5.2 },
      "visitors": { "value": 567, "change": 3.1 },
      "visits": { "value": 890, "change": 4.0 },
      "bounces": { "value": 200, "change": -1.0 },
      "totaltime": { "value": 123456, "change": 10.0 }
    }
    """
    start_ts = int(datetime(start_at.year, start_at.month, start_at.day).timestamp() * 1000)
    end_ts = int(datetime(end_at.year, end_at.month, end_at.day, 23, 59, 59).timestamp() * 1000)
    return await _request(
        f"/api/websites/{config.UMAMI_WEBSITE_ID}/stats",
        params={"startAt": start_ts, "endAt": end_ts},
    )


async def fetch_daily_series(start_at: date, end_at: date) -> list[dict]:
    """
    拉取逐日数据（用于趋势分析）
    需 Umami 的 /api/websites/{id}/pageviews endpoint（series 模式）
    返回 [{"x": "2026-06-15", "y": 234}, ...]
    """
    start_ts = int(datetime(start_at.year, start_at.month, start_at.day).timestamp() * 1000)
    end_ts = int(datetime(end_at.year, end_at.month, end_at.day, 23, 59, 59).timestamp() * 1000)
    data = await _request(
        f"/api/websites/{config.UMAMI_WEBSITE_ID}/pageviews",
        params={
            "startAt": start_ts,
            "endAt": end_ts,
            "unit": "day",
            "timezone": "Asia/Shanghai",
        },
    )
    return data.get("pageviews", [])


# ============================================================
# 结构化输出（给上层 Metrics 用）
# ============================================================

async def collect_daily_umami(target_date: date) -> dict:
    """
    采集单个日期的 Umami 数据，返回标准化 dict
    """
    # 前一天数据用于环比
    yesterday = target_date - timedelta(days=1)
    today_stats = await fetch_website_stats(target_date, target_date)
    yesterday_stats = await fetch_website_stats(yesterday, yesterday)

    def _pv(stats):    return stats.get("pageviews", {}).get("value", 0)
    def _uv(stats):    return stats.get("visitors", {}).get("value", 0) or stats.get("uniques", {}).get("value", 0)
    def _bounces(stats): return stats.get("bounces", {}).get("value", 0)
    def _total_time(stats): return stats.get("totaltime", {}).get("value", 0)
    def _visits(stats): return stats.get("visits", {}).get("value", 0)

    pv_today = _pv(today_stats)
    pv_yesterday = _pv(yesterday_stats)
    uv_today = _uv(today_stats)
    uv_yesterday = _uv(yesterday_stats)
    visits_today = _visits(today_stats)
    visits_yesterday = _visits(yesterday_stats)
    total_time_today = _total_time(today_stats)
    total_time_yesterday = _total_time(yesterday_stats)
    bounces_today = _bounces(today_stats)
    bounces_yesterday = _bounces(yesterday_stats)

    # 平均时长（秒）：总时长 / 访问次数
    avg_duration_today = (total_time_today / visits_today) if visits_today > 0 else 0
    avg_duration_yesterday = (total_time_yesterday / visits_yesterday) if visits_yesterday > 0 else 0

    # 跳出率
    bounce_rate_today = (bounces_today / visits_today) if visits_today > 0 else 0
    bounce_rate_yesterday = (bounces_yesterday / visits_yesterday) if visits_yesterday > 0 else 0

    def _change_pct(curr, prev):
        if prev == 0:
            return None  # 无法计算环比
        return round((curr - prev) / prev * 100, 1)

    return {
        "date": target_date.isoformat(),
        "pv": pv_today,
        "pv_change_pct": _change_pct(pv_today, pv_yesterday),
        "uv": uv_today,
        "uv_change_pct": _change_pct(uv_today, uv_yesterday),
        "visits": visits_today,
        "avg_duration_sec": round(avg_duration_today, 1),
        "avg_duration_change_pct": _change_pct(avg_duration_today, avg_duration_yesterday),
        "bounce_rate": round(bounce_rate_today, 3),
        "bounce_rate_change_pct": _change_pct(bounce_rate_today, bounce_rate_yesterday),
    }
