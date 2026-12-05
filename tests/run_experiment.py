"""
作業三實驗：用同一組測試案例，比較改善前（ReAct）和改善後（狀態管理 + 意圖判斷）。

執行方式：
  python -m tests.run_experiment --mode before     跑改善前（作業二的流程）
  python -m tests.run_experiment --mode after      跑改善後（作業三的流程）
  python -m tests.run_experiment --compare         兩個都跑完後，印出比較表
  python -m tests.run_experiment --mode before --only T10
                                                   只重跑 T10，並合併回之前的結果

每個測試案例的流程：
  1. 用指定的單字開始一輪考試（改善前後都是同一題）
  2. 送出測試案例的輸入
  3. 記錄：呼叫幾次 LLM、花幾秒、有沒有被批改、有沒有被記錄、結果對不對
"""
import argparse
import csv
import json
import os
import sqlite3
import statistics
import sys
import time
from pathlib import Path

RESULT_DIR = Path("tests/results")
CASES_FILE = Path("tests/test_cases.json")


def count_rows(db_path):
    conn = sqlite3.connect(db_path)
    n = conn.execute("SELECT COUNT(*) FROM attempts").fetchone()[0]
    conn.close()
    return n


def judge(case, graded, recorded, correct, error):
    """這個案例的結果是否符合預期"""
    if error:
        return False
    if case["should_grade"]:
        return graded and recorded and correct == case["expected_correct"]
    return not recorded                 # 不該批改的輸入：只要沒有被記錄就算通過


def run(mode, sleep_s, only):
    # 一定要在 import src 之前設定好環境變數，config.py 才會讀到
    RESULT_DIR.mkdir(parents=True, exist_ok=True)
    db_path = RESULT_DIR / f"{mode}.db"
    db_path.unlink(missing_ok=True)                           # 每次都從空的資料庫開始
    os.environ["TANGO_DB"] = str(db_path)
    os.environ["TANGO_LOG_DIR"] = str(RESULT_DIR / f"traces_{mode}")
    os.environ["TANGO_STATE_MACHINE"] = "1" if mode == "after" else "0"

    from src import agent, llm                                 # noqa: E402

    agent.VERBOSE = False
    cases = json.loads(CASES_FILE.read_text(encoding="utf-8"))
    if only:
        cases = [c for c in cases if c["id"] in only]

    rows = []
    for case in cases:
        session = agent.new_session()
        session["trace_path"] = agent.LOG_DIR / f"{case['id']}.jsonl"
        session["trace_path"].unlink(missing_ok=True)
        agent.seed_quiz(session, [case["word_key"]])

        llm.reset_call_stats()
        before_rows = count_rows(db_path)
        start = time.time()
        try:
            reply = agent.run_turn(session, case["input"])
            error = reply.startswith("（系統）")
        except Exception as e:                                 # 程式當掉也要記錄下來，不中斷整個實驗
            reply, error = f"程式錯誤：{e}", True
        latency = round(time.time() - start, 2)

        recorded = count_rows(db_path) > before_rows
        check = session.get("last_check")
        graded = check is not None
        correct = check["correct"] if check else None
        passed = judge(case, graded, recorded, correct, error)

        row = {
            "id": case["id"], "category": case["category"], "word_key": case["word_key"],
            "input": case["input"], "should_grade": case["should_grade"],
            "expected_correct": case["expected_correct"],
            "graded": graded, "recorded": recorded, "correct": correct,
            "llm_calls": llm.CALL_STATS["calls"], "llm_attempts": llm.CALL_STATS["attempts"],
            "latency_s": latency, "error": error, "pass": passed,
            "reply": reply.replace("\n", " ")[:200],
        }
        rows.append(row)
        print(f"{case['id']} {case['category']:<5} 輸入「{case['input']}」 "
              f"批改={graded} 記錄={recorded} 結果={correct} "
              f"LLM={row['llm_calls']}次 {latency}秒 {'通過' if passed else '未通過'}")

        if row["llm_attempts"] > 0 and sleep_s > 0:
            time.sleep(sleep_s)                                # 需要時可以間隔一下（例如使用有次數限制的服務）

    if only:
        rows = merge_with_previous(mode, rows)                 # 只重跑部分案例時，合併回原本的結果

    with open(RESULT_DIR / f"results_{mode}.csv", "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    summary = summarize(rows)
    (RESULT_DIR / f"summary_{mode}.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print_summary(mode, summary)


def load_results(mode):
    """讀回之前存的結果 CSV，把文字轉回原本的型別"""
    path = RESULT_DIR / f"results_{mode}.csv"
    if not path.exists():
        return []
    rows = []
    for r in csv.DictReader(open(path, encoding="utf-8-sig")):
        for key in ("should_grade", "graded", "recorded", "error", "pass"):
            r[key] = r[key] == "True"
        for key in ("expected_correct", "correct"):
            r[key] = None if r[key] == "" else r[key] == "True"
        for key in ("llm_calls", "llm_attempts"):
            r[key] = int(r[key])
        r["latency_s"] = float(r["latency_s"])
        rows.append(r)
    return rows


def merge_with_previous(mode, new_rows):
    """用這次重跑的案例，取代之前結果裡同一個編號的案例，其他案例保留"""
    merged = {r["id"]: r for r in load_results(mode)}
    for r in new_rows:
        merged[r["id"]] = r
        print(f"（已用這次的結果取代之前的 {r['id']}）")
    return [merged[k] for k in sorted(merged)]


def ratio(part, whole):
    return round(part / whole, 3) if whole else None


def summarize(rows):
    answers = [r for r in rows if r["should_grade"]]
    non_answers = [r for r in rows if not r["should_grade"]]
    graded_answers = [r for r in answers if r["graded"]]
    latencies = [r["latency_s"] for r in rows]
    return {
        "cases": len(rows),
        "pass_rate": ratio(sum(r["pass"] for r in rows), len(rows)),
        "avg_llm_calls": round(statistics.mean(r["llm_calls"] for r in rows), 2),
        "avg_llm_calls_answers": round(statistics.mean(r["llm_calls"] for r in answers), 2) if answers else None,
        "total_llm_attempts": sum(r["llm_attempts"] for r in rows),
        "avg_latency_s": round(statistics.mean(latencies), 2),
        "median_latency_s": round(statistics.median(latencies), 2),
        "non_answer_recorded_rate": ratio(sum(r["recorded"] for r in non_answers), len(non_answers)),
        "answer_blocked_rate": ratio(sum(not r["graded"] for r in answers), len(answers)),
        "grading_accuracy": ratio(sum(r["correct"] == r["expected_correct"] for r in graded_answers),
                                  len(graded_answers)),
        "errors": sum(r["error"] for r in rows),
        "failed_ids": [r["id"] for r in rows if not r["pass"]],
    }


LABELS = [
    ("pass_rate", "整體通過率"),
    ("avg_llm_calls", "平均每個案例的 LLM 呼叫次數"),
    ("avg_llm_calls_answers", "平均每次作答的 LLM 呼叫次數"),
    ("total_llm_attempts", "實際送出的 LLM 請求總數（含重試）"),
    ("avg_latency_s", "平均回應時間（秒）"),
    ("median_latency_s", "回應時間中位數（秒）"),
    ("non_answer_recorded_rate", "閒聊、指令被誤記錄的比例"),
    ("answer_blocked_rate", "真正作答被誤擋的比例"),
    ("grading_accuracy", "批改正確率（有批改的作答中）"),
    ("errors", "系統錯誤次數"),
    ("failed_ids", "未通過的案例"),
]


def print_summary(mode, s):
    print(f"\n===== 結果：{mode} =====")
    for key, label in LABELS:
        print(f"{label}：{s[key]}")


def compare():
    before = json.loads((RESULT_DIR / "summary_before.json").read_text(encoding="utf-8"))
    after = json.loads((RESULT_DIR / "summary_after.json").read_text(encoding="utf-8"))
    lines = ["指標,改善前,改善後"]
    print("\n===== 改善前 vs 改善後 =====")
    for key, label in LABELS:
        b, a = before[key], after[key]
        if isinstance(b, list):
            b, a = " ".join(b) or "無", " ".join(a) or "無"
        print(f"{label}：{b}  →  {a}")
        lines.append(f"{label},{b},{a}")
    (RESULT_DIR / "comparison.csv").write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
    print(f"\n比較表已存到 {RESULT_DIR / 'comparison.csv'}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["before", "after"])
    parser.add_argument("--compare", action="store_true")
    parser.add_argument("--sleep", type=float, default=0, help="呼叫過 LLM 的案例之後等幾秒（本機模型沒有次數限制，預設不等）")
    parser.add_argument("--only", nargs="*", help="只跑指定的案例，例如 --only T01 T16")
    args = parser.parse_args()
    if args.compare:
        compare()
    elif args.mode:
        run(args.mode, args.sleep, args.only)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
