"""
作業三：考試狀態（State Management）

作業二時，程式自己不知道「現在考到第幾題、這題的答案是什麼」，
全靠 LLM 從對話紀錄裡推測，所以每一步都要問 LLM。
這個物件讓「程式」記住考試進行到哪裡，作答時就不需要再問 LLM。
"""


class QuizState:
    def __init__(self):
        self.questions = []   # 這一輪的題目，每題是 {"word_key", "question", "hint", "direction"}
        self.index = 0        # 現在是第幾題（從 0 開始）
        self.results = []     # 每題的結果，例如 {"word_key": "6:お茶", "status": "correct"}

    def start(self, questions):
        """開始新的一輪"""
        self.questions = list(questions)
        self.index = 0
        self.results = []

    def active(self):
        """是不是正在考試中（還有題目沒答完）"""
        return self.index < len(self.questions)

    def current(self):
        """目前這一題；沒有在考試就回傳 None"""
        if self.active():
            return self.questions[self.index]
        return None

    def finish_current(self, status):
        """記下這題的結果，換下一題。status 是 correct、wrong 或 skipped"""
        self.results.append({"word_key": self.questions[self.index]["word_key"], "status": status})
        self.index += 1

    def question_text(self):
        """目前這一題要顯示給使用者的文字"""
        q = self.current()
        if q.get("direction") == "ja_to_zh":       # 看日文寫中文
            text = f"第 {self.index + 1} 題 / 共 {len(self.questions)} 題\n日文：{q['question']}"
            ask = "請用中文回答意思（不會的話可以輸入「下一題」）："
        else:                                       # 看中文寫日文（預設）
            text = f"第 {self.index + 1} 題 / 共 {len(self.questions)} 題\n中文意思：{q['question']}"
            ask = "請用日文回答（不會的話可以輸入「下一題」）："
        if q.get("hint"):
            text += f"\n提示：{q['hint']}"
        return text + "\n" + ask

    def summary_text(self):
        """這一輪結束時的總結"""
        correct = 0
        missed = []
        for r in self.results:
            if r["status"] == "correct":
                correct += 1
            else:
                missed.append(r["word_key"].split(":", 1)[1])
        text = f"這一輪結束！{len(self.results)} 題中答對 {correct} 題。"
        if missed:
            text += "\n答錯或跳過的字：" + "、".join(missed)
        return text + "\n想再考幾題，或想看看自己的弱點，都可以跟我說。"
