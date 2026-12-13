"""
作業三：判斷使用者的輸入是不是在作答（Guardrail）

作業二時，考試中不管使用者說什麼，LLM 都可能把它當成答案拿去批改、記錄，
例如「哈哈」、「下一題」都被記成答錯。
這裡在批改之前，先用規則判斷使用者的意圖，分成三類：
  answer   作答：拿去批改並記錄
  command  指令：例如「下一題」，公布答案、不記錄
  chat     閒聊：不批改、不記錄，交給 LLM 回應
"""
import re

from src.grading import KANJI_PATTERN, ROMAJI_PATTERN, kanji_only, masu_to_plain, normalize

KANA_PATTERN = re.compile(r"[぀-ゟ゠-ヿ]")   # 平假名、片假名
SKIP_WORDS = ["下一題", "跳過", "不知道", "不會", "放棄", "pass", "skip"]


def build_vocab_kanji(words):
    """單字表裡所有字的漢字寫法（包含動詞原形），用來辨認「答了別的單字」"""
    forms = set()
    for w in words:
        if w["kanji"]:
            forms.add(w["kanji"])
        converted = masu_to_plain(w["kanji"], w["kana"][0])
        if converted and converted[0]:
            forms.add(converted[0])
    return forms


def classify_input(text, word, vocab_kanji, direction="zh_to_ja"):
    """
    判斷使用者在考試中的輸入是什麼意圖。
    direction：這一題的題型，zh_to_ja（看中文寫日文）或 ja_to_zh（看日文寫中文）
    回傳 {"intent": "answer" / "command" / "chat", "reason": 判斷理由}
    """
    t = normalize(text or "")
    if not t:
        return {"intent": "chat", "reason": "空白輸入"}

    has_kana = KANA_PATTERN.search(t) is not None

    # 看日文寫中文的題目：答案本來就是中文，沒辦法用「有沒有假名」分辨閒聊，
    # 所以除了指令以外都當成作答（已知限制：這種題型的閒聊會被當成答錯）
    if direction == "ja_to_zh":
        lower = t.lower()
        for w in SKIP_WORDS:
            if w in lower:
                return {"intent": "command", "reason": f"包含指令詞「{w}」"}
        return {"intent": "answer", "reason": "看日文寫中文的題目，非指令一律視為作答"}

    # 1. 指令：沒有假名，而且包含「下一題」這類詞
    if not has_kana:
        lower = t.lower()
        for w in SKIP_WORDS:
            if w in lower:
                return {"intent": "command", "reason": f"包含指令詞「{w}」"}

    # 2. 有假名 → 一定是在用日文作答
    if has_kana:
        return {"intent": "answer", "reason": "含有假名"}

    # 3. 只有英文字母 → 視為用羅馬拼音作答（批改時會依規則判錯）
    if ROMAJI_PATTERN.search(t) and not KANJI_PATTERN.search(t):
        return {"intent": "answer", "reason": "只有英文字母，視為羅馬拼音作答"}

    # 4. 只有漢字：跟題目有相同的漢字，或是單字表裡的字 → 作答
    expected = set(kanji_only(word["kanji"]))
    converted = masu_to_plain(word["kanji"], word["kana"][0])
    if converted and converted[0]:
        expected |= set(kanji_only(converted[0]))
    if set(kanji_only(t)) & expected:
        return {"intent": "answer", "reason": "和題目有相同的漢字"}
    if t in vocab_kanji:
        return {"intent": "answer", "reason": "是單字表裡的另一個字"}

    # 5. 其他：沒有假名，也跟題目無關 → 閒聊
    return {"intent": "chat", "reason": "沒有假名，也和題目無關"}
