"""
Insight Engine — LLM 分析层
统一使用 Anthropic SDK（Anthropic Messages API）：
  - DeepSeek: 通过其 /anthropic 兼容端点，模型 deepseek-v4-pro，启用 thinking
  - Claude: 原生 Anthropic API

职责：接收 Metrics + Anomalies → 构建 prompt → 调用 LLM → 返回日报 Markdown
"""
from anthropic import Anthropic

from src.analyzers.metrics import DailyMetrics
from src.analyzers.anomaly_detector import Anomaly
from src.collectors.game_data import DESIGN_NOTES
import config


_PROMPT_TEMPLATE: str | None = None


def _load_prompt_template() -> str:
    global _PROMPT_TEMPLATE
    if _PROMPT_TEMPLATE is None:
        prompt_path = config.PROJECT_ROOT / "src" / "prompts" / "daily_report.md"
        if prompt_path.exists():
            _PROMPT_TEMPLATE = prompt_path.read_text(encoding="utf-8")
        else:
            _PROMPT_TEMPLATE = ""
    return _PROMPT_TEMPLATE


def _build_context(
    metrics: DailyMetrics,
    anomalies: list[Anomaly],
    game_events: dict | None = None,
    weekly_trend: dict | None = None,
) -> str:
    """把结构化数据转成 LLM 可读的文本上下文"""

    def _change_str(val: float | None) -> str:
        if val is None:
            return "--"
        arrow = "+" if val > 0 else "-" if val < 0 else "0"
        return f"{arrow}{abs(val):.1f}%"

    ending_str = ", ".join(
        f"{k}: {v}次" for k, v in sorted(
            metrics.ending_distribution.items(),
            key=lambda x: x[1], reverse=True,
        )[:5]
    ) if metrics.ending_distribution else "无数据"

    tags_str = ", ".join(
        f"#{k}: {v}" for k, v in sorted(
            metrics.tags_distribution.items(),
            key=lambda x: x[1], reverse=True,
        )[:5]
    ) if metrics.tags_distribution else "无数据"

    # 判断报告类型（单日 / 聚合）
    is_aggregated = "~" in (metrics.date or "")
    time_label = "报告周期" if is_aggregated else "日期"
    report_type_hint = "聚合报告（多日汇总）" if is_aggregated else "单日报告"

    context = f"""## {time_label}: {metrics.date}（{report_type_hint}）

> **已知设计背景（分析时请注意）：**
> - {DESIGN_NOTES['share_removed']}
> - {DESIGN_NOTES['round_complete_multi']}
> - {DESIGN_NOTES['supabase_only_completed']}

### 网站流量（Umami CSV 导出）
- PV: {metrics.pv}（环比 {_change_str(metrics.pv_change_pct)}）
- UV (Supabase 跨天去重): {metrics.uv}（环比 {_change_str(metrics.uv_change_pct)}）

### 游戏漏斗（Session 级别，基于 Umami 事件）
> 指标算法说明：
> - 完成率 = summary_reached / engaged_sessions（分母排除"点开但零 round"的人，他们和只浏览无区别）
> - 重玩率 = restart_clicked / summary_reached
> - 时长 = first_round → summary 时间差的中位数（排除 landing page 浏览时间）
> - 跳出率 = 有 game_started 但无任何 round_complete 的 session 占比

- 游戏开始 (sessions): {metrics.visits}
- 完成 (sessions): {metrics.total_plays}
- 完成率: {metrics.clear_rate:.1%}
- 重玩率: {metrics.replay_rate:.1%}
- 跳出率: {metrics.bounce_rate:.1%}
- 平均时长 (中位数): {metrics.avg_duration_display}

### 游戏行为（Supabase）
- 独立玩家 (跨天去重): {metrics.unique_players}
- 新玩家 (playthrough=1): {metrics.new_players} / 重玩 (playthrough>1): {metrics.replay_players}
- 平均企业匹配度: {metrics.avg_enterprise_match if metrics.avg_enterprise_match is not None else '无数据'}
- 平均人性残余: {metrics.avg_human_remainder if metrics.avg_human_remainder is not None else '无数据'}

### 结局分布 (Top 5)
{ending_str}

### 标签分布 (Top 5)
{tags_str}
"""

    # 游戏事件（Umami 埋点 — 比 Supabase 更细粒度）
    if game_events and game_events.get("game_started_count", 0) > 0:
        ge = game_events
        context += f"""
### 游戏内事件（Umami 埋点）
- 游戏开始: {ge.get('game_started_count', 0)}次
- 通关完成: {ge.get('round_complete_count', 0)}次
- Boss 战完成: {ge.get('boss_battle_count', 0)}次
- 导师战完成: {ge.get('mentor_battle_count', 0)}次
- 成就解锁: {ge.get('achievement_count', 0)}次
- 重开次数: {ge.get('restart_count', 0)}次
- 分享次数: {ge.get('share_count', 0)}次

**Boss R9 选项分布:**
{_format_dist(ge.get('boss_r9_option_distribution', {}))}

**Boss R10 身份选择分布:**
{_format_dist(ge.get('boss_r10_identity_distribution', {}))}

**导师 Q5（成长意义）选项分布:**
{_format_dist(ge.get('mentor_q5_distribution', {}))}

**导师 Q6（AI替代）选项分布:**
{_format_dist(ge.get('mentor_q6_distribution', {}))}
"""

    # 异常
    if anomalies:
        anomaly_lines = ["## 规则引擎检测到的异常\n"]
        for i, a in enumerate(anomalies, 1):
            anomaly_lines.append(f"{i}. [{a.level.value.upper()}] **{a.metric}**: {a.description}")
            if a.evidence:
                anomaly_lines.append(f"   - 证据: {a.evidence}")
            if a.suggestion_hint:
                anomaly_lines.append(f"   - 检查方向: {a.suggestion_hint}")
            anomaly_lines.append("")
        context += "\n".join(anomaly_lines)
    else:
        context += "\n## 异常检测\n今日未检测到显著异常。\n"

    # 周趋势
    if weekly_trend and weekly_trend.get("days"):
        context += "\n## 过去7天趋势\n"
        context += "| 日期 | 游玩次数 | 独立玩家 | 通关率 |\n"
        context += "|------|----------|----------|--------|\n"
        for d in weekly_trend["days"]:
            context += f"| {d['date'][5:]} | {d['plays']} | {d['players']} | {d['clear_rate']:.0%} |\n"
        context += f"\n日均游玩: {weekly_trend['avg_daily_plays']}，日均独立玩家: {weekly_trend['avg_daily_players']}\n"

    return context


def _format_dist(dist: dict[str, int]) -> str:
    """格式化选项分布为可读字符串（key 已经是人类可读标签）"""
    if not dist:
        return "无数据"
    total = sum(dist.values())
    items = []
    for label, count in sorted(dist.items(), key=lambda x: x[1], reverse=True):
        pct = count / total * 100 if total > 0 else 0
        items.append(f"{label}: {count}次 ({pct:.0f}%)")
    return ", ".join(items)


# ============================================================
# LLM 调用 — 统一通过 Anthropic SDK
# ============================================================

def generate_insights(
    metrics: DailyMetrics,
    anomalies: list[Anomaly],
    weekly_trend: dict | None = None,
    game_events: dict | None = None,
) -> str:
    """
    调用 LLM 生成日报分析内容。
    返回: 完整的日报 Markdown 字符串
    """
    provider = config.LLM_PROVIDER

    if provider == "none":
        raise ValueError("LLM_PROVIDER 设为 'none'，无可用 LLM")

    template = _load_prompt_template()
    context = _build_context(metrics, anomalies, game_events, weekly_trend)

    user_prompt = (
        f"请基于以下数据，按模板生成今天的日报（日期：{metrics.date}）：\n\n"
        f"{context}\n\n"
        f"请严格遵循模板格式，输出完整日报。"
    )

    # 根据 provider 选择 API key / base_url / model
    if provider == "deepseek":
        api_key = config.DEEPSEEK_API_KEY
        base_url = config.DEEPSEEK_BASE_URL
        model = config.DEEPSEEK_MODEL
        use_thinking = True
        thinking_budget = config.DEEPSEEK_THINKING_BUDGET
        max_tokens = config.DEEPSEEK_MAX_TOKENS
    elif provider == "anthropic":
        api_key = config.ANTHROPIC_API_KEY
        base_url = "https://api.anthropic.com"
        model = config.ANTHROPIC_MODEL
        use_thinking = False
        thinking_budget = 0
        max_tokens = 4096
    else:
        raise ValueError(f"不支持的 LLM provider: {provider}")

    if not api_key:
        raise ValueError(f"{provider} API key 未设置")

    client = Anthropic(api_key=api_key, base_url=base_url)

    # 构建请求参数
    kwargs: dict = dict(
        model=model,
        max_tokens=max_tokens,
        system=template,
        messages=[{"role": "user", "content": user_prompt}],
    )

    # DeepSeek v4-pro: 启用 extended thinking（Anthropic 兼容的 thinking 参数）
    if use_thinking:
        kwargs["thinking"] = {
            "type": "enabled",
            "budget_tokens": thinking_budget,
        }
        # thinking 模式下 temperature 必须为 1 或不传
        # max_tokens 必须大于 thinking_budget

    message = client.messages.create(**kwargs)

    # Anthropic Messages API 返回 content 列表，取第一个 text block
    content = ""
    for block in message.content:
        if block.type == "text":
            content += block.text

    if not content:
        raise ValueError(f"{provider} 返回空响应")

    # Token 用量
    usage = message.usage
    print(f"  [OK] {provider} tokens: input={usage.input_tokens}, "
          f"output={usage.output_tokens}, total={usage.input_tokens + usage.output_tokens}")

    return content
