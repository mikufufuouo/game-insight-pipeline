# Game Insight Pipeline Skill

Generate data analysis reports for 《重新做人》game using Umami CSV exports + Supabase + DeepSeek LLM.

## When to use

- User says "/game-insight", "跑报告", "游戏分析", "数据日报", "版本报告"
- User wants to analyze game data across versions or weeks
- User has new Umami CSV exports to analyze

## Usage

### Quick commands (user-facing)

```
/game-insight                    # 当前版本报告（默认 v4.0+）
/game-insight all                # 跑所有三个版本报告（v1~v2, v3.0, v4.0）
/game-insight week               # 本周周报
/game-insight folder <path>      # 指定 CSV 文件夹（新导出的数据）
```

### What you do when invoked

1. Check if user provided a folder path (new Umami export). If yes, update `config.UMAMI_CSV_DATA_DIR` or use `--csv-dir` flag.
2. Determine report type (version/week/all).
3. Run the pipeline from `D:\Projects\game-insight-pipeline\`.
4. Present the key findings to the user.

## How to run the pipeline

The pipeline is at `D:\Projects\game-insight-pipeline\`. All commands must be run from that directory.

```bash
cd D:/Projects/game-insight-pipeline

# Single version report
python main.py --period version

# Specific version
python main.py --period version --date 2026-05-20   # v1~v2
python main.py --period version --date 2026-05-25   # v3.0
python main.py --period version --date 2026-06-10   # v4.0

# Weekly report
python main.py --period week

# With custom CSV folder
python main.py --period version --csv-dir "C:\Users\32372\Desktop\20260519-20260615"

# Raw mode (no LLM, just data)
python main.py --period version --raw
```

## Version timeline

| Version | Date Range | Key Feature |
|---------|-----------|-------------|
| v1.0~v2.0 | 2026-05-19 ~ 2026-05-21 | Social loop + Boss战重做 |
| v3.0 | 2026-05-22 ~ 2026-06-02 | 导师战+图鉴+6轮固定 |
| v4.0 | 2026-06-03 ~ present | 局外养成/12天赋系统 |

## Dealing with new Umami exports

When the user exports new data from Umami, they get a folder like `C:\Users\32372\Desktop\20260519-20260615`.

**You should:**
1. Tell the user: "新数据放桌面就行，我自动检测最新的文件夹"
2. Check `C:\Users\32372\Desktop\` for folders matching the pattern `2026*`
3. Use the latest one automatically
4. Or accept an explicit path

**The pipeline reads CSV files directly from the folder** — no copying needed. Just pass the folder path via `--csv-dir`.

## Report output

Reports are saved to `D:\Projects\game-insight-pipeline\data\reports\` with filenames like `2026-06-15.md`.

After running, read the latest report and summarize key findings for the user:
- Core metrics (players, plays, clear rate, replay rate)
- Anomalies detected
- Key insights from LLM analysis
- Actionable suggestions (P0/P1/P2)

## Config / credentials

API keys are in `D:\Projects\game-insight-pipeline\.env`. If the pipeline fails with auth errors, check the `.env` file.

Supabase credentials and DeepSeek API key are already configured.
