# Game Insight Pipeline — Claude 协作指南

## 项目定位

游戏数据分析 Pipeline：Umami CSV + Supabase → Metrics → Rule Engine → LLM → Reporter。

不是 AI 聊天机器人，是五层分析架构。异常由代码规则发现，LLM 负责解释和建议。

## 每次代码改动后（自动执行，不需用户提醒）

1. 更新 `代码改动日志.md`（末尾追加带日期的 entry）
2. 更新 memory `project_game_insight_agent.md` 的"当前状态"段
3. `git add -A && git commit -m "描述改动"`
4. `git push`

## 关键路径

- 项目根目录：`D:\Projects\game-insight-pipeline\`
- 入口：`python main.py --period version`
- 报告输出：`data/reports/`
- 改动日志：`代码改动日志.md`
- GitHub：`https://github.com/mikufufuouo/game-insight-pipeline`

## 常用命令

```bash
cd D:/Projects/game-insight-pipeline
python main.py --period version                    # 当前版本报告
python main.py --period version --date 2026-05-20  # 指定版本
python main.py --period week                        # 本周周报
python main.py --raw                                # 跳过 LLM
python main.py --csv-dir "桌面路径"                 # 新 CSV 数据
```

## 数据源

- Umami CSV：`C:\Users\32372\Desktop\20260519-20260615\`（website_event.csv + event_data.csv）
- Supabase：plays 表（URL/key 在 `.env` 和 `config.py`）
- 选项映射：`src/collectors/game_data.py`（事件名→人类可读标签 + 设计笔记）

## 指标算法（用户指定，不要改）

- 完成率 = `summary_reached / engaged_sessions`（分母排除"点开但零 round"的人——他们和只浏览无区别）
- 重玩率 = `restart_clicked / summary_reached`
- 时长 = `first_round → summary` 中位数
- 跳出率 = game_started 但零 round 的 session 占比

## 版本时间线

在 `config.py` 的 `VERSION_TIMELINE`，新增版本在那里加。

## API 配置

`.env` 文件（gitignored）：
- `DEEPSEEK_API_KEY` — DeepSeek API key
- `DEEPSEEK_BASE_URL=https://api.deepseek.com/anthropic` — Anthropic 兼容端点
- `DEEPSEEK_MODEL=deepseek-v4-pro`
- `SUPABASE_ANON_KEY` — Supabase anon key（已在 config.py 默认值）
