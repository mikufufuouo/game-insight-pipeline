#!/usr/bin/env python3
"""
Game Insight Pipeline — 主入口

用法：
    python main.py                          # 本周周报（默认，数据聚合 Mon-Sun）
    python main.py --period version         # 版本报告（自动检测当前版本）
    python main.py --period week            # 本周周报（显式指定）
    python main.py --date 2026-06-03        # 从指定日期开始的周报
    python main.py --period version --date 2026-05-22  # v3.0 版本报告
    python main.py --raw                    # 降级模式：不用 LLM，纯数据报告
    python main.py --dry-run                # 只采集+分析，不保存报告
"""
import argparse
import sys
from datetime import date, datetime
from pathlib import Path

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

try:
    from dotenv import load_dotenv
    env_path = Path(__file__).parent / ".env"
    if env_path.exists():
        load_dotenv(env_path)
except ImportError:
    pass

from src.collectors import supabase
from src.analyzers.metrics import compute_weekly_trend
from src.analyzers.anomaly_detector import detect_anomalies
from src.analyzers.aggregator import (
    aggregate_daily_data, get_week_range, get_version_range,
)
from src.analyzers.insight_engine import generate_insights
from src.reporters.markdown_report import save_report, save_report_raw, build_raw_report
import config


def run_pipeline(
    target_date: date,
    period: str = "week",
    use_llm: bool = True,
    dry_run: bool = False,
):
    """执行完整 pipeline（支持周报/版本报聚合）"""
    csv_dir = config.UMAMI_CSV_DATA_DIR

    # ---- 确定聚合范围 ----
    if period == "version":
        version_name, start_date, end_date = get_version_range(target_date)
        period_label = f"版本报告: {version_name}"
    else:
        start_date, end_date = get_week_range(target_date)
        period_label = f"周报: {start_date.isoformat()} ~ {end_date.isoformat()}"

    print(f"\n{'='*60}")
    print(f"  Game Insight Pipeline -- {period_label}")
    print(f"{'='*60}\n")

    # ---- Step 1: 数据聚合 ----
    print(f"[1/5] 聚合数据 ({start_date.isoformat()} ~ {end_date.isoformat()})...")
    agg = aggregate_daily_data(start_date, end_date, csv_dir)

    metrics = agg["aggregated_metrics"]
    game_events = agg["aggregated_game_events"]
    days_with = agg["days_with_data"]
    total_days = agg["total_days"]

    print(f"  [OK] {total_days}天中 {days_with}天有数据")
    print(f"  [OK] 总 PV={metrics.pv}, 总 Plays={metrics.total_plays}, "
          f"通关率={metrics.clear_rate:.0%}")

    # ---- Step 2: 周趋势 (全量数据) ----
    print("[2/5] 计算指标...")
    # 用 Supabase 全量数据做周趋势（不管聚合范围）
    historical = supabase.fetch_historical_plays(days_back=7)
    weekly_trend = compute_weekly_trend(metrics, historical, days_back=7)
    print(f"  [OK] 近7天日均游玩: {weekly_trend['avg_daily_plays']} 次/天")

    # ---- Step 3: 异常检测 ----
    print("[3/5] 规则引擎检测异常...")
    anomalies = detect_anomalies(metrics, None)  # 聚合模式无"昨天"对比
    if anomalies:
        for a in anomalies:
            print(f"  [!] [{a.level.value.upper()}] {a.metric}: {a.description[:80]}")
    else:
        print("  [OK] 未检测到显著异常")

    # ---- Step 4: LLM 分析 ----
    report_content: str | None = None
    has_llm = _has_llm_key()

    if use_llm and has_llm:
        provider = config.LLM_PROVIDER
        print(f"[4/5] {provider.upper()} API 生成分析...")
        try:
            # 注入聚合上下文
            enhanced_metrics = metrics
            enhanced_metrics.date = period_label

            report_content = generate_insights(
                enhanced_metrics, anomalies, weekly_trend, game_events,
            )
            print("  [OK] LLM 分析完成")
        except Exception as e:
            print(f"  [FAIL] LLM 调用失败: {e}")
            print("  --> 降级为纯数据报告")
            use_llm = False
    else:
        if not use_llm:
            print("[4/5] 跳过 LLM 分析 (--raw 模式)")
        else:
            missing = []
            if not config.DEEPSEEK_API_KEY:
                missing.append("DEEPSEEK_API_KEY")
            if not config.ANTHROPIC_API_KEY:
                missing.append("ANTHROPIC_API_KEY")
            print(f"[4/5] 跳过 LLM 分析 (未设置 API key: {', '.join(missing)})")

    # ---- Step 5: 输出 ----
    if not dry_run:
        print("[5/5] 保存报告...")
        label = end_date.isoformat()
        if report_content:
            report_path = save_report(report_content, date.fromisoformat(label))
        else:
            raw_content = build_raw_report(metrics, anomalies, weekly_trend, game_events)
            report_path = save_report_raw(raw_content, date.fromisoformat(label))
        print(f"  [OK] 报告已保存: {report_path}")
    else:
        print("[5/5] dry-run 模式，不保存报告")

    # ---- Summary ----
    print(f"\n{'='*60}")
    print(f"  Pipeline 完成 ({period_label})")
    print(f"  聚合: {days_with}/{total_days}天有数据 | "
          f"{metrics.total_plays} plays | {metrics.clear_rate:.0%} 通关率")
    print(f"  异常: {len(anomalies)} 条")
    print(f"  模式: {'LLM 分析 (' + config.LLM_PROVIDER + ')' if report_content else '纯数据'}")
    print(f"{'='*60}\n")


def _has_llm_key() -> bool:
    provider = config.LLM_PROVIDER
    if provider == "deepseek":
        return bool(config.DEEPSEEK_API_KEY)
    elif provider == "anthropic":
        return bool(config.ANTHROPIC_API_KEY)
    return False


def main():
    parser = argparse.ArgumentParser(
        description="Game Insight Pipeline -- 游戏数据分析报告（周报/版本报）",
    )
    parser.add_argument("--date", type=str, default=None,
                        help="目标日期 (YYYY-MM-DD)，默认今天")
    parser.add_argument("--period", type=str, default="week",
                        choices=["week", "version"],
                        help="报告类型: week=周报（聚合周一~周日）, version=版本报告（自动检测） (default: week)")
    parser.add_argument("--raw", action="store_true",
                        help="降级模式：跳过 LLM，仅输出数据报告")
    parser.add_argument("--dry-run", action="store_true",
                        help="只采集+分析，不保存文件")
    parser.add_argument("--provider", type=str, default=None,
                        choices=["deepseek", "anthropic", "none"],
                        help="LLM 后端选择（覆盖 config.LLM_PROVIDER）")
    parser.add_argument("--csv-dir", type=str, default=None,
                        help="Umami CSV 导出目录路径")
    args = parser.parse_args()

    if args.provider:
        config.LLM_PROVIDER = args.provider
    if args.csv_dir:
        config.UMAMI_CSV_DATA_DIR = args.csv_dir

    target_date = date.today()
    if args.date:
        try:
            target_date = datetime.strptime(args.date, "%Y-%m-%d").date()
        except ValueError:
            print(f"日期格式错误: {args.date}，应为 YYYY-MM-DD")
            return

    use_llm = not args.raw
    run_pipeline(target_date, period=args.period, use_llm=use_llm,
                 dry_run=args.dry_run)


if __name__ == "__main__":
    main()
