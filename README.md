# Game Insight Pipeline

**基于真实玩家行为数据的自动化游戏分析工具** — 不是 AI 套壳，是 Collector → Metrics → Rule Engine → LLM → Reporter 五层分析架构。

为讽刺校招异化游戏《[重新做人](https://xinxulab.com/chongxinzuoren/)》搭建，处理 28 天、28,000+ 条真实玩家事件数据，自动产出结构化版本分析报告。

---

## 一句话说清

> ChatGPT 没法分析你的游戏玩家数据。这个 Pipeline 能。

---

## 架构

```
Umami CSV (28K events) + Supabase (plays table)
         │
    ┌────▼─────┐
    │ Collector │  CSV 解析 + Supabase 查询
    └────┬─────┘
         │
    ┌────▼─────┐
    │  Metrics  │  Session 级漏斗 + 中位数时长 + 选项分布
    └────┬─────┘
         │
    ┌────▼─────┐
    │Rule Engine│  6 条代码规则检测异常（不靠 LLM）
    └────┬─────┘
         │
    ┌────▼─────┐
    │LLM Insight│  DeepSeek v4-pro 解释原因 + 给优化建议
    └────┬─────┘
         │
    ┌────▼─────┐
    │ Reporter  │  Markdown 日报 / 周报 / 版本报告
    └──────────┘
```

**关键设计**：异常由代码规则发现，LLM 只负责解释和给建议。不是"把数据丢给 GPT"。

---

## 实际产出（三版本对比）

基于 2026/5/19 → 6/15 全量数据，分析游戏三个大版本：

| | v1~v2 社交流量 | v3.0 导师+图鉴 | v4.0 局外养成 |
|---|---|---|---|
| 独立玩家 | **82 人** | 10 人 | 34 人 |
| 完成率 | 54.8% | 44.0% | 50.9% |
| 跳出率 | 20.3% | 24.0% | 21.1% |
| 重玩率 | 57.7% | 50.0% | 110.3% |
| 时长(中位) | 5m22s | 8m28s | 7m21s |

**从数据中发现**：
- v3.0 加 mentor 战后完成率掉了 11 个百分点 → v4.0 加局外养成（打完赚点数）后回升到 51%
- 20% 的人点"开始游戏"后连第一个回合都不打就退出了 — onboarding 问题，非内容问题
- Boss R9 选项 57% 集中在"不问了，我需要这份工作" — 玩家顺从倾向的实证

完整报告：[v1~v2](data/reports/2026-05-21.md) · [v3.0](data/reports/2026-06-02.md) · [v4.0](data/reports/2026-06-15.md)

---

## 技术栈

- **语言**：Python 3.12
- **数据源**：Umami Analytics CSV + Supabase PostgreSQL
- **LLM**：DeepSeek v4-pro（Anthropic 兼容端点，thinking budget 16384）
- **分析**：Session 级事件漏斗（按 event_id 去重 + session 分类）
- **输出**：Markdown 结构化报告（6 章节固定模板）

---

## 快速开始

```bash
# 1. 克隆
git clone <repo-url>
cd game-insight-pipeline
pip install -r requirements.txt

# 2. 配置 API key
cp .env.example .env
# 编辑 .env，填入 DEEPSEEK_API_KEY

# 3. 导出 Umami 数据到桌面，然后运行
python main.py --period version --csv-dir "C:\Users\...\Desktop\20260519-20260615"

# 或：纯数据模式（不需要 LLM）
python main.py --period version --raw
```

---

## 命令参考

```bash
python main.py                          # 本周周报（默认）
python main.py --period version         # 当前版本报告
python main.py --period version --date 2026-05-25  # 指定版本
python main.py --raw                    # 跳过 LLM，纯数据
python main.py --dry-run                # 只跑不保存
```

Claude Code 用户：`/game-insight`（已安装 skill）

---

## 项目结构

```
game-insight-pipeline/
├── main.py                     # CLI 入口
├── config.py                   # 配置 + 版本时间线 + 异常阈值
├── src/
│   ├── collectors/
│   │   ├── csv_collector.py    # Umami CSV 解析（web + 游戏事件）
│   │   ├── supabase.py         # Supabase 通关记录
│   │   └── game_data.py        # 选项映射 + 设计笔记
│   ├── analyzers/
│   │   ├── metrics.py          # 指标计算（DailyMetrics dataclass）
│   │   ├── session_funnel.py   # Session 级漏斗分析（核心模块）
│   │   ├── anomaly_detector.py # Rule Engine（6 条异常检测规则）
│   │   ├── aggregator.py       # 多日聚合器（周报/版本报告）
│   │   └── insight_engine.py   # LLM 分析（DeepSeek Anthropic 端点）
│   ├── prompts/
│   │   └── daily_report.md     # LLM 系统 prompt（6 章节模板）
│   └── reporters/
│       └── markdown_report.py  # 报告保存 + 降级方案
├── data/reports/               # 生成的报告
└── .claude/skills/             # Claude Code skill 定义
```

---

## 作者

为《重新做人》游戏搭建的数据分析基础设施。游戏本身在 [xinxulab.com/chongxinzuoren](https://xinxulab.com/chongxinzuoren/) 可在线体验。
