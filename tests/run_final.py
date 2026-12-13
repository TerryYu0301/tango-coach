"""
期末測試：用 20 個測試案例檢查最終系統（作業三的流程 + 期末補做的功能）。

執行方式（需要先打開 Ollama）：
  python -m tests.run_final

測試案例在 tests/final_cases.json，分成三種：
  command：送出一句指令（例如「考我第 6 課 2 題」），檢查有沒有開始考試、課數、題數、題型、呼叫的工具
  quiz   ：先用指定的單字開始一輪考試，再送出一句輸入，檢查有沒有批改、記錄、對錯、由誰判斷
  pick   ：先在測試資料庫放入作答紀錄，再呼叫 pick_words，檢查出題順序
有 "llm_down": true 的案例，會故意讓程式連不到 Ollama，測試規則備援。

結果存在 tests/results_final/：
  final_results.csv   每個案例的預期輸出、實際輸出、結果
  final_results.md    同樣內容的表格（可直接貼進報告）
  traces/Fxx.jsonl    每個案例的執行紀錄
"""
import csv
import json
import os
import sqlite3
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

RESULT_DIR = Path("tests/results_final")
CASES_FILE = Path("tests/final_cases.json")
UNREACHABLE = "http://127.0.0.1:9"          # 一定連不上的位址，用來模擬 Ollama 沒開


def count_rows(db_path):
    conn = sqlite3.connect(db_path)
    n = conn.execute("SELECT COUNT(*) FROM attempts").fetchone()[0]
    conn.close()
    return n


def read_trace(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main():
    # 一定要在 import src 之前設定好環境變數，config.py 才會讀到
    RESULT_DIR.mkdir(parents=True, exist_ok=True)
    db_path = RESULT_DIR / "final.db"
    db_path.unlink(missing_ok=True)
    os.environ["TANGO_DB"] = str(db_path)
    os.environ["TANGO_LOG_DIR"] = str(RESULT_DIR / "traces")
    os.environ["TANGO_STATE_MACHINE"] = "1"

    from src import agent, llm                                # noqa: E402
    from src.db import init_db, record_result                 # noqa: E402
    from src.tools import pick_words                          # noqa: E402

    agent.VERBOSE = False
    real_host = llm.OLLAMA_HOST
    cases = json.loads(CASES_FILE.read_text(encoding="utf-8"))
    rows = []

    for case in cases:
        llm.OLLAMA_HOST = UNREACHABLE if case.get("llm_down") else real_host
        llm.reset_call_stats()
        exp = case["expect"]
        actual = {}
        reply = ""
        start = time.time()

        try:
            if case["kind"] == "pick":
                # 用獨立的暫存資料庫，放入指定的作答紀錄（[word_key, 對錯, 幾天前]）
                tmp_db = Path(tempfile.mkdtemp()) / "pick.db"
                init_db(tmp_db)
                for key, ok, days_ago in case["seed"]:
                    record_result(key, int(key.split(":")[0]), "測試", ok, None, tmp_db)
                    if days_ago:
                        t = (datetime.now() - timedelta(days=days_ago)).isoformat(timespec="seconds")
                        conn = sqlite3.connect(tmp_db)
                        conn.execute("UPDATE attempts SET created_at = ? WHERE word_key = ?", (t, key))
                        conn.commit()
                        conn.close()
                r = pick_words(agent.WORDS, n=case["n"], lesson=case["lesson"], db_path=tmp_db)
                actual["order"] = [[item["reason"], item["word_key"]] for item in r.get("picked", [])]
                reply = "、".join(f"{reason}:{key.split(':')[1]}" for reason, key in actual["order"])
            else:
                session = agent.new_session()
                session["trace_path"] = agent.LOG_DIR / f"{case['id']}.jsonl"
                session["trace_path"].unlink(missing_ok=True)
                if case["kind"] == "quiz":
                    agent.seed_quiz(session, [case["word_key"]], case.get("direction", "zh_to_ja"))
                before = count_rows(db_path)
                reply = agent.run_turn(session, case["input"])
                actual["recorded"] = count_rows(db_path) > before
                trace = read_trace(session["trace_path"])

                if case["kind"] == "quiz":
                    check = session.get("last_check")
                    actual["graded"] = check is not None
                    actual["correct"] = check["correct"] if check else None
                    for t in trace:
                        if t["type"] == "intent":
                            actual["intent"] = t["data"]["intent"]
                        if t["type"] == "observation" and t["data"].get("tool") == "check_answer":
                            actual["judged_by"] = t["data"]["result"].get("judged_by")
                else:
                    quiz = session["quiz"]
                    actual["quiz_started"] = quiz.active()
                    if quiz.active():
                        actual["n"] = len(quiz.questions)
                        actual["lesson"] = int(quiz.questions[0]["word_key"].split(":")[0])
                        actual["direction"] = quiz.questions[0].get("direction", "zh_to_ja")
                    actual["tools"] = [t["data"]["tool"] for t in trace if t["type"] == "action"]
                    actual["fallback"] = reply.startswith("（LLM 目前無法使用")
            error = None
        except Exception as e:                                    # 程式當掉也記錄下來，不中斷測試
            error = f"{type(e).__name__}: {e}"
        latency = round(time.time() - start, 2)

        # 比對預期
        problems = []
        if error:
            problems.append(f"程式錯誤 {error}")
        for key, want in exp.items():
            if key == "judged_by":
                got = actual.get("judged_by") or ""
                ok = got == want if ":" in want else got.split(":")[0] == want
            elif key == "tool":
                got = actual.get("tools", [])
                ok = want in got
            elif key == "reply_contains":
                got = reply[:30]
                ok = want in reply
            elif key == "order":
                got = actual.get("order", [])
                ok = len(got) == len(want) and all(
                    g[0] == w[0] and (w[1] is None or g[1] == w[1]) for g, w in zip(got, want))
            else:
                got = actual.get(key)
                ok = got == want
            if not ok:
                problems.append(f"{key} 預期 {want}，實際 {got}")

        passed = not problems
        shown = {k: v for k, v in actual.items() if k not in ("order",)}
        actual_text = "；".join(f"{k}={v}" for k, v in shown.items())
        if reply:
            actual_text += ("；" if actual_text else "") + "回覆：" + reply.replace("\n", " ")[:60]
        row = {
            "id": case["id"], "category": case["category"], "input": case.get("input") or "（直接呼叫 pick_words）",
            "expected": case["expected_text"], "actual": actual_text, "result": "Pass" if passed else "Fail",
            "problems": "；".join(problems), "llm_calls": llm.CALL_STATS["calls"], "latency_s": latency,
        }
        rows.append(row)
        print(f"{case['id']} {case['category']:<8} {row['result']}  LLM={row['llm_calls']}次 {latency}秒  {row['problems']}")

    llm.OLLAMA_HOST = real_host

    with open(RESULT_DIR / "final_results.csv", "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    lines = ["| Test ID | 類別 | 輸入 | 預期輸出 | 實際輸出 | 結果 |", "|---|---|---|---|---|---|"]
    for r in rows:
        cell = lambda s: str(s).replace("|", "／")
        lines.append(f"| {r['id']} | {cell(r['category'])} | {cell(r['input'])} | {cell(r['expected'])} | "
                     f"{cell(r['actual'])} | {r['result']} |")
    passed = sum(r["result"] == "Pass" for r in rows)
    lines.append("")
    lines.append(f"共 {len(rows)} 個案例，{passed} 個 Pass，{len(rows) - passed} 個 Fail。"
                 f"模型：{llm.LLM_MODEL}，執行時間：{datetime.now().isoformat(timespec='minutes')}")
    (RESULT_DIR / "final_results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n共 {len(rows)} 個案例，{passed} 個 Pass，{len(rows) - passed} 個 Fail")
    print(f"結果已存到 {RESULT_DIR}/final_results.csv 和 final_results.md")


if __name__ == "__main__":
    main()
