"""
Rule Engine — 基于规则的异常检测
原则：LLM 不负责发现异常，异常由代码规则识别；LLM 负责解释和给建议。
"""
from dataclasses import dataclass, field
from enum import Enum

from src.analyzers.metrics import DailyMetrics
import config


class AnomalyLevel(str, Enum):
    WARNING = "warning"    # 轻微偏离
    ALERT = "alert"        # 显著异常
    CRITICAL = "critical"  # 严重异常


@dataclass
class Anomaly:
    """一条异常记录"""
    metric: str                        # 指标名
    level: AnomalyLevel                # 严重程度
    description: str                   # 人类可读描述
    current_value: float | int         # 当前值
    previous_value: float | int | None  # 对比值
    change_pct: float | None = None    # 变化百分比
    evidence: str = ""                 # 证据/上下文
    suggestion_hint: str = ""          # 给 LLM 的建议方向


def detect_anomalies(today: DailyMetrics, yesterday: DailyMetrics | None = None) -> list[Anomaly]:
    """
    对单日指标做规则异常检测
    规则：
      1. 同比骤降（PV/UV/时长 降幅 > 阈值）
      2. 通关率/重玩率 绝对值骤降
      3. 样本量过低（数据不可信）

    返回异常列表，按严重程度排序
    """
    anomalies: list[Anomaly] = []
    T = config.THRESHOLDS

    # === 样本量检查 ===
    if today.uv < T["min_daily_users_for_analysis"]:
        anomalies.append(Anomaly(
            metric="uv",
            level=AnomalyLevel.WARNING,
            description=f"日活用户仅 {today.uv} 人，样本量不足以支持可靠分析",
            current_value=today.uv,
            previous_value=None,
            evidence="各指标波动可能由随机因素主导",
            suggestion_hint="跳过深度分析，仅记录基础指标",
        ))

    if yesterday is None:
        return anomalies

    # === PV 同比骤降 ===
    if yesterday.pv > 0:
        pv_drop = (yesterday.pv - today.pv) / yesterday.pv
        if pv_drop >= T["pv_drop_ratio"]:
            anomalies.append(Anomaly(
                metric="pv",
                level=AnomalyLevel.ALERT if pv_drop >= 0.5 else AnomalyLevel.WARNING,
                description=f"PV 环比骤降 {pv_drop:.0%}（{yesterday.pv} → {today.pv}）",
                current_value=today.pv,
                previous_value=yesterday.pv,
                change_pct=round(pv_drop * 100, 1),
                evidence=f"昨日 PV {yesterday.pv}，今日 {today.pv}",
                suggestion_hint="检查是否有外部引流中断、周末效应、或页面加载问题",
            ))

    # === UV 同比骤降 ===
    if yesterday.uv > 0:
        uv_drop = (yesterday.uv - today.uv) / yesterday.uv
        if uv_drop >= T["uv_drop_ratio"]:
            anomalies.append(Anomaly(
                metric="uv",
                level=AnomalyLevel.ALERT if uv_drop >= 0.5 else AnomalyLevel.WARNING,
                description=f"UV 环比骤降 {uv_drop:.0%}（{yesterday.uv} → {today.uv}）",
                current_value=today.uv,
                previous_value=yesterday.uv,
                change_pct=round(uv_drop * 100, 1),
                evidence=f"昨日 UV {yesterday.uv}，今日 {today.uv}",
                suggestion_hint="检查流量来源变化、SEO/分享链接是否失效",
            ))

    # === 平均时长骤降 ===
    if yesterday.avg_duration_sec > 0:
        dur_drop = (yesterday.avg_duration_sec - today.avg_duration_sec) / yesterday.avg_duration_sec
        if dur_drop >= T["duration_drop_ratio"]:
            anomalies.append(Anomaly(
                metric="avg_duration_sec",
                level=AnomalyLevel.WARNING,
                description=f"平均时长环比下降 {dur_drop:.0%}（{yesterday.avg_duration_display} → {today.avg_duration_display}）",
                current_value=today.avg_duration_sec,
                previous_value=yesterday.avg_duration_sec,
                change_pct=round(dur_drop * 100, 1),
                evidence=f"昨日平均 {yesterday.avg_duration_display}，今日 {today.avg_duration_display}",
                suggestion_hint="检查新用户占比是否上升（新用户时长通常更短）、首页加载速度",
            ))

    # === 通关率绝对值骤降 ===
    if yesterday.clear_rate > 0 and today.total_plays >= 10:
        clear_drop = yesterday.clear_rate - today.clear_rate
        if clear_drop >= T["clear_rate_drop_absolute"]:
            anomalies.append(Anomaly(
                metric="clear_rate",
                level=AnomalyLevel.ALERT if clear_drop >= 0.2 else AnomalyLevel.WARNING,
                description=f"通关率骤降 {clear_drop:.0%}（{yesterday.clear_rate:.0%} → {today.clear_rate:.0%}）",
                current_value=today.clear_rate,
                previous_value=yesterday.clear_rate,
                change_pct=None,
                evidence=f"昨日通关率 {yesterday.clear_rate:.0%}，今日 {today.clear_rate:.0%}",
                suggestion_hint="检查每日新增用户是否集中在困难关卡、是否有某 Boss 通过率异常",
            ))

    # === 重玩率绝对值骤降 ===
    if yesterday.replay_rate > 0 and today.unique_players >= 10:
        replay_drop = yesterday.replay_rate - today.replay_rate
        if replay_drop >= T["replay_rate_drop_absolute"]:
            anomalies.append(Anomaly(
                metric="replay_rate",
                level=AnomalyLevel.WARNING,
                description=f"重玩率下降 {replay_drop:.0%}（{yesterday.replay_rate:.0%} → {today.replay_rate:.0%}）",
                current_value=today.replay_rate,
                previous_value=yesterday.replay_rate,
                change_pct=None,
                evidence=f"昨日重玩率 {yesterday.replay_rate:.0%}，今日 {today.replay_rate:.0%}",
                suggestion_hint="检查结局多样性是否足够、新玩家是否理解重玩价值",
            ))

    # === PV/UV 比异常（可能表示刷量或机器人）===
    if today.uv > 10:
        pv_uv_ratio = today.pv / today.uv
        if pv_uv_ratio > 10:  # 人均 PV > 10，可能异常
            anomalies.append(Anomaly(
                metric="pv_uv_ratio",
                level=AnomalyLevel.WARNING,
                description=f"PV/UV 比异常偏高（{pv_uv_ratio:.1f}），单用户平均访问 {pv_uv_ratio:.0f} 页",
                current_value=round(pv_uv_ratio, 1),
                previous_value=None,
                evidence=f"今日 PV {today.pv}，UV {today.uv}",
                suggestion_hint="检查是否有刷量行为或爬虫访问",
            ))

    # 按严重程度排序
    level_order = {AnomalyLevel.CRITICAL: 0, AnomalyLevel.ALERT: 1, AnomalyLevel.WARNING: 2}
    anomalies.sort(key=lambda a: level_order[a.level])

    return anomalies
