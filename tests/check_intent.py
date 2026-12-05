"""
作業三：不需要 API 金鑰就能跑的檢查

用測試資料集的 21 個案例，檢查 src/intent.py 的意圖判斷結果，
確認和實驗報告寫的一致：
  - 應該批改的作答（should_grade = True）→ 判為 answer
  - 「下一題」「不知道」這類輸入 → 判為 command
  - 其他非作答的輸入 → 判為 chat
  - T21「公園」是報告中寫明的已知限制，會被誤判為 chat

執行方式：python -m tests.check_intent
"""
import json
from pathlib import Path

from src.config import VOCAB_PATH
from src.db import make_word_key
from src.intent import build_vocab_kanji, classify_input
from src.tools import load_vocab

KNOWN_LIMITATION = {"T21"}      # 報告第五節第 4 點


def expected_intent(case):
    if case["should_grade"]:
        return "answer"
    if case["category"] == "指令":
        return "command"
    return "chat"


def main():
    r = load_vocab(VOCAB_PATH)
    words = r["words"] if isinstance(r, dict) else r
    by_key = {make_word_key(w): w for w in words}
    vocab_kanji = build_vocab_kanji(words)

    path = Path(__file__).parent / "test_cases.json"
    cases = json.loads(path.read_text(encoding="utf-8"))
    cases = cases["cases"] if isinstance(cases, dict) else cases

    matched, unexpected = 0, []
    for c in cases:
        got = classify_input(c["input"], by_key[c["word_key"]], vocab_kanji)
        want = expected_intent(c)
        if got["intent"] == want:
            mark = "符合"
            matched += 1
        elif c["id"] in KNOWN_LIMITATION:
            mark = "已知限制"
        else:
            mark = "不符合"
            unexpected.append(c["id"])
        print(f"{c['id']}  {c['input']:<8}  預期 {want:<7}  實際 {got['intent']:<7}  {mark}（{got['reason']}）")

    print(f"\n{len(cases)} 個案例中，{matched} 個符合預期，"
          f"已知限制 {len(KNOWN_LIMITATION)} 個，非預期錯誤 {len(unexpected)} 個 {unexpected}")


if __name__ == "__main__":
    main()
