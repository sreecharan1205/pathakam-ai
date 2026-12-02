"""
stress_test.py - run the FULL pipeline (search -> rerank -> LLM -> citation check) on many
realistic, varied questions and save every result, so mistakes can be found and fixed.

HOW TO RUN (from the project folder, with (.venv) active; needs the dense index and .env):
    python scripts\\stress_test.py                    # all questions (about 30-40 minutes)
    python scripts\\stress_test.py --only te02 fp01   # just these question ids
    python scripts\\stress_test.py --fresh            # forget old results and start again
    python scripts\\stress_test.py --failed           # re-run only questions that were not "ok"

    It is safe to stop it with Ctrl + C: results are saved after every question, and the next
    run continues where it stopped (questions already answered are skipped, unless --fresh).

INPUT:  data/eval/stress_questions.jsonl  - one question per line:
        {"id", "category", "question", "expected" (a short note), "should_refuse" (true/false/null)}
OUTPUT: data/eval/stress_results.jsonl    - the full result of answer.py for every question,
        including the LLM's raw text before the citation check (raw_answer) and the
        retrieved chunk ids, so every mistake can be traced to the step that caused it.

WHY THE PAUSE: Groq's free tier allows about 8,000 tokens per minute, and one question uses
about 3,000 (passages + answer). PAUSE_SECONDS between LLM calls keeps us under the limit.
Questions refused before the LLM (low retrieval score) need no pause.

DAILY LIMIT: Groq's free tier also allows only 200,000 tokens PER DAY (about 65 questions).
A full run of 70 questions does not fit in one day: in run 2 the last 3 questions failed with
"llm_unavailable". Use --failed to re-run just those the next day.
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # so "src" can be imported

from src.generate.answer import Answerer, InvalidQuestion   # noqa: E402

QUESTIONS_FILE = Path("data/eval/stress_questions.jsonl")
RESULTS_FILE = Path("data/eval/stress_results.jsonl")
PAUSE_SECONDS = 25


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def verdict(item: dict, result: dict) -> str:
    """Quick automatic check: did it refuse when it should (and answer when it should)?"""
    if item["should_refuse"] is None:
        return "check"
    if item["should_refuse"] == result["refused"]:
        return "ok"
    return "WRONG-REFUSAL" if result["refused"] else "SHOULD-HAVE-REFUSED"


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the pipeline on the stress-test questions.")
    parser.add_argument("--only", nargs="*", help="question ids to run, e.g. te02 fp01")
    parser.add_argument("--fresh", action="store_true", help="delete old results first")
    parser.add_argument("--failed", action="store_true",
                        help="re-run only questions whose last verdict was not ok/check")
    parser.add_argument("--pause", type=int, default=PAUSE_SECONDS, help="seconds between LLM calls")
    args = parser.parse_args()

    questions = load_jsonl(QUESTIONS_FILE)
    if args.failed:
        args.only = [r["id"] for r in load_jsonl(RESULTS_FILE)
                     if r["verdict"] not in ("ok", "check") or r.get("refusal_reason") == "llm_unavailable"]
        print(f"Re-running {len(args.only)} question(s) that failed: {' '.join(args.only)}")
    if args.only:
        questions = [q for q in questions if q["id"] in args.only]
    if args.fresh and RESULTS_FILE.exists():
        RESULTS_FILE.unlink()
    done = {r["id"] for r in load_jsonl(RESULTS_FILE)}
    if args.only:                                   # re-running chosen ids replaces their results
        kept = [r for r in load_jsonl(RESULTS_FILE) if r["id"] not in args.only]
        RESULTS_FILE.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in kept),
                                encoding="utf-8")
        done -= set(args.only)
    todo = [q for q in questions if q["id"] not in done]
    print(f"{len(todo)} question(s) to run ({len(done)} already done). Loading models...")

    answerer = Answerer()
    counts = {}
    unavailable_in_a_row = 0
    for i, item in enumerate(todo, start=1):
        try:
            result = answerer.answer(item["question"])
        except InvalidQuestion as error:
            result = {"refused": True, "refusal_reason": f"invalid: {error}", "answer": "",
                      "provider": None}
        except Exception as error:                  # keep going; record what went wrong
            result = {"refused": True, "refusal_reason": f"ERROR: {type(error).__name__}: {error}",
                      "answer": "", "provider": None}
        check = verdict(item, result)
        counts[check] = counts.get(check, 0) + 1
        record = {**item, "verdict": check, **result}
        with RESULTS_FILE.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

        reason = f" ({result['refusal_reason']})" if result["refused"] else ""
        first_line = (result.get("answer") or "").replace("\n", " ")[:90]
        print(f"[{i}/{len(todo)}] {item['id']:5} {check:19} refused={result['refused']}{reason}")
        print(f"        {first_line}")
        if result.get("error"):
            print(f"        error: {result['error'][:300]}")

        unavailable_in_a_row = unavailable_in_a_row + 1 if result.get("refusal_reason") == "llm_unavailable" else 0
        if unavailable_in_a_row == 2:
            print("\nThe LLM failed twice in a row - probably Groq's daily token limit (200,000).")
            print("Stopped. Next time run:  python scripts\\stress_test.py --failed   (then without options")
            print("to continue with the questions not asked yet).")
            break
        if result.get("provider") and i < len(todo):
            time.sleep(args.pause)                  # stay under the free-tier token limit

    answerer.search.close()
    print(f"\nDone. Summary: {counts}")
    print(f"Results saved to {RESULTS_FILE}")


if __name__ == "__main__":
    main()
