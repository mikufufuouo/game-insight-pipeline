"""
Game Insight Pipeline — 配置文件
所有敏感凭据通过环境变量注入，本地开发用 .env 文件
"""
import os
from pathlib import Path

# === 项目路径 ===
PROJECT_ROOT = Path(__file__).parent
DATA_DIR = PROJECT_ROOT / "data"
REPORTS_DIR = DATA_DIR / "reports"

# === Supabase ===
SUPABASE_URL = os.getenv("SUPABASE_URL", "https://qdujgdwzvirzihwushve.supabase.co")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")  # backend 读写用
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY", "sb_publishable_jPy5-iWEnhhb4ytpSsVcvg_1XJRvI37")

# === Umami ===
UMAMI_BASE_URL = os.getenv("UMAMI_BASE_URL", "https://cloud.umami.is")
UMAMI_WEBSITE_ID = os.getenv("UMAMI_WEBSITE_ID", "832f0e71-a804-450c-abf5-708b63b076b7")
UMAMI_USERNAME = os.getenv("UMAMI_USERNAME", "")
UMAMI_PASSWORD = os.getenv("UMAMI_PASSWORD", "")
UMAMI_API_TOKEN = os.getenv("UMAMI_API_TOKEN", "")  # 优先用 token，其次用 username/password

# === Umami CSV 导出数据（替代 API）===
UMAMI_CSV_DATA_DIR = os.getenv(
    "UMAMI_CSV_DATA_DIR",
    r"C:\Users\32372\Desktop\20260519-20260615",
)

# === Anthropic (Claude API) — 原生 Anthropic ===
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-6")

# === DeepSeek API（Anthropic 兼容端点）===
# DeepSeek 提供 /anthropic 路径，可以直接用 Anthropic SDK 调用
# 模型: deepseek-v4-pro（支持 thinking）
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/anthropic")
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-v4-pro")
DEEPSEEK_THINKING_BUDGET = int(os.getenv("DEEPSEEK_THINKING_BUDGET", "16384"))  # thinking token 预算
DEEPSEEK_MAX_TOKENS = int(os.getenv("DEEPSEEK_MAX_TOKENS", "8192"))  # 输出 token 上限（日报 6 章节，8192 够不截断）

# === LLM 引擎选择 ===
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "deepseek")  # "deepseek" | "anthropic" | "none"

# === 《重新做人》版本时间线（用于版本报告聚合）===
# 每个版本：{ name, start, end }，end=None 表示当前在线版本
VERSION_TIMELINE = [
    {"name": "v1.0~v2.0 社交流量时代",  "start": "2026-05-19", "end": "2026-05-21",
     "note": "Social loop + Boss战重做，完成率 51-59%，重玩率 31-42%"},
    {"name": "v3.0 导师战+图鉴",        "start": "2026-05-22", "end": "2026-06-02",
     "note": "Mentor空判+6轮固定+图鉴，完成率跃至80%，重玩率67%"},
    {"name": "v4.0 局外养成系统",        "start": "2026-06-03", "end": None,
     "note": "12天赋+人才点数+loadout，首个完整局外养成线上版"},
]

# === 指标阈值（用于异常检测规则）===
THRESHOLDS = {
    "pv_drop_ratio": 0.3,          # PV 环比下降超过 30% → 异常
    "uv_drop_ratio": 0.3,          # UV 环比下降超过 30% → 异常
    "duration_drop_ratio": 0.3,    # 平均时长下降超过 30% → 异常
    "clear_rate_drop_absolute": 0.1,  # 通关率下降超过 10 个百分点 → 异常
    "replay_rate_drop_absolute": 0.1,  # 重玩率下降超过 10 个百分点 → 异常
    "boss_pass_drop_absolute": 0.15,   # Boss 通过率下降超过 15 个百分点 → 异常
    "min_daily_users_for_analysis": 5,  # 日活低于此值不生成完整日报（样本太小）
}
