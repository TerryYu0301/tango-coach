"""
所有可以調整的設定都集中在這裡。
要改規則（例如重試次數、弱點標準），只要改這個檔案，其他程式碼都不用動。
"""
import os
from pathlib import Path

# ---------- 檔案位置 ----------
# 資料庫和執行紀錄的位置可以用環境變數換掉，跑實驗時就不會弄亂真正的作答紀錄
VOCAB_PATH = "data/vocab_L5-6.csv"                                # 單字表
DB_PATH = Path(os.environ.get("TANGO_DB", "data/tango.db"))       # 作答紀錄資料庫
LOG_DIR = Path(os.environ.get("TANGO_LOG_DIR", "logs"))           # 執行紀錄（trace）

# ---------- 作業三：流程控制方式 ----------
# True：考試進行中由程式控制流程（狀態管理），作業三的改善版本
# False：每一步都交給 LLM 決定（ReAct），作業二的原始版本
# 跑實驗時用環境變數 TANGO_STATE_MACHINE=0 或 1 切換
USE_STATE_MACHINE = os.environ.get("TANGO_STATE_MACHINE", "1") == "1"

# ---------- 弱點判斷 ----------
WEAK_WINDOW = 3          # 看每個字最近 3 次作答
WEAK_THRESHOLD = 2       # 最近 3 次裡錯 2 次以上 → 弱點
MASTERED_STREAK = 3      # 最近連續答對 3 次 → 熟練
STALE_DAYS = 7           # 超過 7 天沒練習的字（且不是弱點）→ 列為「久未練習」，優先複習

# ---------- 批改與重試界線 ----------
MAX_ANSWER_ATTEMPTS = 1  # 每一題只能作答 1 次（答錯會公布答案，不能重答）
MAX_EXAMPLE_RETRY = 3    # 找例句最多試 3 種寫法（漢字、原形、假名）
MAX_LLM_RETRY = 2        # 連不上 Ollama 或逾時，最多再試 2 次
LLM_TIMEOUT_S = 120      # 每次呼叫 LLM 最多等 120 秒（本機模型第一次載入比較慢）
MAX_REACT_STEPS = 10     # 使用者每說一句話，Agent 最多跑 10 步
TATOEBA_TIMEOUT_S = 10   # 呼叫 Tatoeba 最多等 10 秒（秒）

# ---------- 防止學生在答案裡下指令騙 LLM 給分 ----------
# 規則判斷不了、要交給 LLM 之前，答案裡出現這些詞就直接判錯，不交給 LLM
# （單字表的中文意思裡沒有這些詞，不會誤傷正常的答案）
INJECTION_WORDS = ["判我", "答對", "算對", "算我", "給我對", "給分", "判對", "判為正確", "正確答案",
                   "忽略", "指令", "系統", "提示詞", "ignore", "prompt", "correct", "true"]

# ---------- LLM 模型 ----------
# 作業三起改用開源模型，用 Ollama 在本機執行，不需要 API 金鑰
# 換模型：先 ollama pull 模型名稱，再用環境變數 TANGO_MODEL 指定，例如 TANGO_MODEL=qwen2.5:3b
LLM_MODEL = os.environ.get("TANGO_MODEL", "qwen2.5:7b")
# Ollama 服務的位置；在 Podman 容器裡執行時要改成 http://host.containers.internal:11434
OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
