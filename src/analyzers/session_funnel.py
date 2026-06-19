"""
Session Funnel 分析器 — 基于 Umami 事件做 session 级别的漏斗指标

核心概念：
  - 有效 session：有 game_started + 至少打了一个 round 的 session（过滤"点进来就退"的）
  - 完成 session：有 summary_reached 的 session（真正玩到结算页）
  - 时长：completed session 内 game_started → summary_reached 或最终 boss 事件的时间差

重算指标（替代 Supabase 的 100% 通关率、session PV span 的虚假时长）：
  - 完成率 = summary_reached sessions / game_started sessions
  - 重玩率 = restart_clicked events / summary_reached sessions
  - 平均时长 = 完成 session 的 game_started → 最终事件 时间差的中位数
"""

import csv
from datetime import datetime
from collections import defaultdict
from pathlib import Path


def _parse_event_csv(path: str | Path) -> list[dict]:
    """读取 event_data.csv，只保留需要的列"""
    rows = []
    with open(path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append({
                "session_id": row.get("session_id", "").strip(),
                "event_id": row.get("event_id", "").strip(),
                "event_name": row.get("event_name", "").strip(),
                "created_at": row.get("created_at", "").strip(),
            })
    return rows


def analyze_session_funnel(
    data_dir: str | Path,
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict:
    """
    分析所有 session 的漏斗指标。

    返回:
      {
        "total_game_starts": int,       # 有多少个 session 开始了游戏
        "engaged_sessions": int,         # 打了至少 1 个 round 的 session（过滤 bounce）
        "completed_sessions": int,        # 到达 summary 的 session
        "bounced_sessions": int,         # 只开始没打任何 round 就退了的
        "completion_rate": float,        # completed / total_game_starts
        "bounce_rate": float,            # bounced / total_game_starts
        "restart_events": int,           # restart_clicked 事件数
        "replay_rate": float,            # restart_events / completed_sessions
        "avg_duration_sec": float,       # 完成 session 的平均时长（中位数）
        "median_rounds_per_session": int, # 每个完成 session 的中位 round 数
        "daily_breakdown": [...],        # 逐日分解
      }
    """
    all_rows = _parse_event_csv(Path(data_dir) / "event_data.csv")

    # 按日期过滤
    if start_date or end_date:
        filtered = []
        for r in all_rows:
            day = r["created_at"][:10] if r["created_at"] else ""
            if start_date and day < start_date:
                continue
            if end_date and day > end_date:
                continue
            filtered.append(r)
        all_rows = filtered

    # === 按 session_id 分组 ===
    # session_events[sid] = { event_name: set of event_ids }
    session_events: dict[str, dict[str, set]] = defaultdict(lambda: defaultdict(set))
    # session_times[sid] = { event_name: [timestamps] }
    session_times: dict[str, dict[str, list[datetime]]] = defaultdict(lambda: defaultdict(list))

    for r in all_rows:
        sid = r["session_id"]
        ename = r["event_name"]
        eid = r["event_id"]
        ts_str = r["created_at"]
        if not sid or not ename:
            continue

        session_events[sid][ename].add(eid)
        if ts_str:
            try:
                session_times[sid][ename].append(datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S"))
            except ValueError:
                pass

    # === 分类每个 session ===
    total_game_starts = 0
    engaged_sessions = 0
    completed_sessions = 0
    bounced_sessions = 0
    durations: list[float] = []
    rounds_per_session: list[int] = []

    # 逐日统计
    daily_data: dict[str, dict] = defaultdict(lambda: {
        "game_starts": 0, "engaged": 0, "completed": 0, "restarts": 0, "durations": [],
    })

    for sid, events in session_events.items():
        has_started = "game_started" in events
        if not has_started:
            continue

        total_game_starts += 1

        # 统计 round 数（去重 event_id）
        round_count = len(events.get("round_complete", set()))
        boss_rounds = len(events.get("boss_round_complete", set()))
        mentor_rounds = len(events.get("mentor_round_complete", set()))
        total_rounds = round_count + boss_rounds + mentor_rounds

        has_summary = "summary_reached" in events
        has_any_round = total_rounds > 0

        if has_any_round:
            engaged_sessions += 1
        else:
            bounced_sessions += 1

        if has_summary:
            completed_sessions += 1
            rounds_per_session.append(total_rounds)

            # 时长：game_started 的最早时间 → summary_reached 或最后事件
            start_times = session_times[sid].get("game_started", [])
            summary_times = session_times[sid].get("summary_reached", [])
            boss_times = session_times[sid].get("boss_round_complete", [])

            if start_times:
                t0 = min(start_times)
                if summary_times:
                    t1 = max(summary_times)
                elif boss_times:
                    t1 = max(boss_times)
                else:
                    # fallback: 所有事件的最后时间
                    all_times = []
                    for ts_list in session_times[sid].values():
                        all_times.extend(ts_list)
                    t1 = max(all_times) if all_times else t0

                dur = (t1 - t0).total_seconds()
                if dur > 0:
                    durations.append(dur)

        # 逐日：用 game_started 的第一条时间戳确定日期
        start_times = session_times[sid].get("game_started", [])
        if start_times:
            day = min(start_times).strftime("%Y-%m-%d")
        else:
            # fallback: 用任意事件的时间
            all_ts = []
            for ts_list in session_times[sid].values():
                all_ts.extend(ts_list)
            day = min(all_ts).strftime("%Y-%m-%d") if all_ts else "unknown"

        daily_data[day]["game_starts"] += 1
        if has_any_round:
            daily_data[day]["engaged"] += 1
        if has_summary:
            daily_data[day]["completed"] += 1
            if durations:
                daily_data[day]["durations"].append(durations[-1])

    # restart 事件：按日期统计
    for r in all_rows:
        if r["event_name"] == "restart_clicked":
            day = r["created_at"][:10] if r["created_at"] else ""
            if day:
                daily_data[day]["restarts"] += 1

    # === 计算汇总指标 ===
    total_restarts = sum(d["restarts"] for d in daily_data.values())

    # 中位数时长（比平均数更抗异常值）
    sorted_durations = sorted(durations)
    if sorted_durations:
        n = len(sorted_durations)
        if n % 2 == 0:
            median_duration = (sorted_durations[n // 2 - 1] + sorted_durations[n // 2]) / 2
        else:
            median_duration = sorted_durations[n // 2]
    else:
        median_duration = 0

    # 中位 round 数
    sorted_rounds = sorted(rounds_per_session)
    if sorted_rounds:
        n = len(sorted_rounds)
        median_rounds = sorted_rounds[n // 2]
    else:
        median_rounds = 0

    return {
        "total_game_starts": total_game_starts,
        "engaged_sessions": engaged_sessions,
        "completed_sessions": completed_sessions,
        "bounced_sessions": bounced_sessions,
        # 完成率分母 = engaged（≥1 round），排除"点开就退"的人（他们和只浏览没区别）
        "completion_rate": round(completed_sessions / engaged_sessions, 3) if engaged_sessions > 0 else 0,
        "bounce_rate": round(bounced_sessions / total_game_starts, 3) if total_game_starts > 0 else 0,
        "restart_events": total_restarts,
        "replay_rate": round(total_restarts / completed_sessions, 3) if completed_sessions > 0 else 0,
        "avg_duration_sec_median": round(median_duration, 1),
        "avg_duration_sec_mean": round(sum(durations) / len(durations), 1) if durations else 0,
        "median_rounds_per_session": median_rounds,
        "daily_breakdown": [
            {
                "date": day,
                "game_starts": d["game_starts"],
                "engaged": d["engaged"],
                "completed": d["completed"],
                "completion_rate": round(d["completed"] / d["engaged"], 3) if d.get("engaged", 0) > 0 else 0,
                "restarts": d["restarts"],
                "avg_duration_sec": round(sum(d["durations"]) / len(d["durations"]), 1) if d["durations"] else 0,
            }
            for day, d in sorted(daily_data.items())
        ],
    }
