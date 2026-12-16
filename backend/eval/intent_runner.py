# -*- coding: utf-8 -*-
"""意图识别专用评测驱动器。

与 eval/runner.py（RAG 问答评测）相互独立：本驱动器只读意图数据集，
调用 agent.runtime.intent_router.classify 得到 IntentEnvelope，
再用 eval.judge.score_intent_case / summarize_intents 打分并落盘。

用法（在 backend/ 下，用带全套依赖的解释器）：
    /opt/miniconda3/envs/agentenv/bin/python -m eval.intent_runner --dry-run
    /opt/miniconda3/envs/agentenv/bin/python -m eval.intent_runner --mode dry_run --limit 10
    /opt/miniconda3/envs/agentenv/bin/python -m eval.intent_runner --mode live   # 真实调 LLM
    /opt/miniconda3/envs/agentenv/bin/python -m eval.intent_runner --category negation  # 单类
"""
from __future__ import annotations

import argparse
import asyncio
import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVAL = ROOT / "eval"
DATASET = EVAL / "intent_cases.jsonl"
RESULTS = EVAL / "results"

VALID_INTENTS = {
    "code_delivery", "stock_analysis", "wechat_publish", "picture_book",
    "artifact_task", "chat", "unknown",
}


def _load(path: Path) -> list:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def validate_dataset(cases: list) -> list[str]:
    """静态校验评测集，返回问题列表（空=通过）。"""
    problems: list[str] = []
    seen: set[str] = set()
    required = {"case_id", "text", "intent", "slots", "need_clarification", "risk_level"}
    for c in cases:
        cid = c.get("case_id", "<无 id>")
        if cid in seen:
            problems.append(f"{cid} case_id 重复")
        seen.add(cid)
        missing = required - set(c)
        if missing:
            problems.append(f"{cid} 缺字段: {sorted(missing)}")
        if c.get("intent") not in VALID_INTENTS:
            problems.append(f"{cid} 非法 intent: {c.get('intent')}")
        if not isinstance(c.get("slots"), dict):
            problems.append(f"{cid} slots 不是对象")
        if not str(c.get("text") or "").strip():
            problems.append(f"{cid} text 为空")
    return problems


async def run_case(case: dict, mode: str) -> dict:
    from agent.runtime.intent_router import classify
    envelope = await classify(
        case["text"], mode=mode, use_llm=(mode == "live"),
    )
    return envelope.model_dump(mode="json")


def print_table(results: list, summary: dict, cases: list) -> None:
    print("-" * 96)
    print(f"{'case_id':<8}{'意图(标/预)':<32}{'槽位F1':>8}{'错派':>6}{'澄清(多/漏)':>12}{'风险':>8}")
    print("-" * 96)
    case_by_text = {c["text"]: c for c in cases}
    for r in results:
        cid = case_by_text.get(r["text"], {}).get("case_id", "?")
        pair = f"{r['expected_intent']}/{r['predicted_intent']}"
        clarify = f"{int(r['unnecessary_clarification'])}/{int(r['missed_clarification'])}"
        print(f"{cid:<8}{pair:<32}{r['slot_f1']:>8.2f}{int(r['wrong_action']):>6}"
              f"{clarify:>12}{r['risk_level']:>8}")
    print("-" * 96)
    print(f"意图准确率 {summary['intent_accuracy']:.3f} | 宏平均 {summary['macro_intent_accuracy']:.3f}")
    print(f"槽位F1 {summary['slot_f1']:.3f} | 错误派发率 {summary['wrong_action_rate']:.3f}（首要）")
    print(f"任务成功率 {summary['task_success_rate']:.3f} | 不必要澄清 {summary['unnecessary_clarification_rate']:.3f}")
    print("分意图准确率:", summary["by_intent_accuracy"])


async def main_async() -> None:
    parser = argparse.ArgumentParser(description="意图识别专用评测驱动器")
    parser.add_argument("--dry-run", action="store_true", help="只校验数据集，不跑分类")
    parser.add_argument("--mode", choices=["dry_run", "live"], default="dry_run",
                        help="dry_run=仅规则层不联网；live=可调用 LLM")
    parser.add_argument("--limit", type=int, default=0, help="只跑前 N 条")
    parser.add_argument("--category", default="", help="只跑指定 category（如 negation）")
    args = parser.parse_args()

    cases = _load(DATASET)
    problems = validate_dataset(cases)
    cats = Counter(c.get("category", "") for c in cases)
    print(f"数据集 {DATASET.name} | {len(cases)} 条 | {len(cats)} 类 | "
          f"校验{'通过' if not problems else '发现 ' + str(len(problems)) + ' 个问题'}")
    for p in problems:
        print("  !", p)
    if args.dry_run:
        raise SystemExit(1 if problems else 0)
    if problems:
        raise SystemExit(2)

    selected = cases
    if args.category:
        selected = [c for c in selected if c.get("category") == args.category]
        if not selected:
            print(f"  ! 无 category={args.category} 的样本")
            raise SystemExit(3)
    if args.limit:
        selected = selected[: args.limit]

    from eval.judge import score_intent_case, summarize_intents

    results, records = [], []
    for case in selected:
        try:
            predicted = await run_case(case, args.mode)
            error = ""
        except Exception as exc:  # noqa: BLE001 - 单条失败不中断整轮
            predicted, error = {}, f"{type(exc).__name__}: {exc}"
            print(f"  ! {case['case_id']} 执行失败: {error}")
        results.append(score_intent_case(case, predicted))
        records.append({
            "case_id": case["case_id"], "category": case.get("category", ""),
            "text": case["text"], "expected": {
                "intent": case["intent"], "slots": case["slots"],
                "need_clarification": case["need_clarification"],
                "risk_level": case["risk_level"],
            },
            "predicted": predicted, "error": error, "mode": args.mode,
        })

    summary = summarize_intents(results)
    # 按 category 分组的错误率，便于定位薄弱表达类型。
    by_category: dict[str, list] = defaultdict(list)
    for case, r in zip(selected, results):
        by_category[case.get("category", "")].append(r)
    summary["by_category"] = {
        cat: {
            "count": len(rs),
            "intent_accuracy": round(sum(x["intent_hit"] for x in rs) / len(rs), 4),
            "wrong_action_rate": round(sum(x["wrong_action"] for x in rs) / len(rs), 4),
        }
        for cat, rs in sorted(by_category.items())
    }
    summary["mode"] = args.mode
    print_table(results, summary, selected)

    RESULTS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    raw = RESULTS / f"intent_{args.mode}_{stamp}.jsonl"
    judged = RESULTS / f"intent_{args.mode}_{stamp}_judged.json"
    raw.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n", encoding="utf-8")
    judged.write_text(json.dumps({"summary": summary, "results": results}, ensure_ascii=False, indent=2),
                      encoding="utf-8")
    print(f"\n原始预测: {raw.relative_to(ROOT)}")
    print(f"判分结果: {judged.relative_to(ROOT)}")


def main() -> None:
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
