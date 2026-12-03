"""
retrieval_check.py - check WHICH PASSAGES the LLM would get, without calling the LLM.

It runs only search, reranking and passage choice (Answerer.retrieve), so it uses no Groq or
Sarvam tokens and can run any time, even when the free daily limit is used up.
For each question it shows the 5 passages chosen now, the 5 the old rule would have chosen,
and whether the document that holds the answer is among them.

RUN (from the project folder, with .venv active):
    python scripts\\retrieval_check.py                 # the questions run 3 got wrong
    python scripts\\retrieval_check.py --all           # all 70 stress questions (a few minutes)
    python scripts\\retrieval_check.py --only en05 ro02
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.generate.answer import Answerer, limit_per_document  # noqa: E402

QUESTIONS = Path("data/eval/stress_questions.jsonl")

# Where the answer is, for the questions that failed in stress test run 3
ANSWER_DOCUMENT = {
    "en05": "aasara_pension_enhancement_2019",     # minimum age 57
    "ro02": "aasara_pension_enhancement_2019",     # Rs.2,016
    "cm04": "aasara_pension_enhancement_2019",     # Rs.2,016 for widows
    "te02": "aasara_pension_enhancement_2019",
    "sc01": "aasara_pension_enhancement_2019",
    "en03": "aasara_pension_enhancement_2019",     # disabled pension Rs.3,016 (worked in run 3)
    "rc01": "aasara_pension_enhancement_2019",     # the 2019 increase (worked in run 3)
    "sc03": "kalyanalakshmi_enhancement_2018",     # Rs.1,00,116
}


class NoLLM:
    """retrieve() only needs the LLM to rewrite follow-ups; these questions have no history."""


def describe(passages: list[tuple[dict, float]]) -> list[str]:
    return [f"{score:6.3f}  {chunk.get('doc_id', '?')}  p{chunk.get('page', '?')}"
            for chunk, score in passages]


def main() -> None:
    parser = argparse.ArgumentParser(description="Show the passages chosen for stress questions (no LLM).")
    parser.add_argument("--all", action="store_true", help="check all stress questions")
    parser.add_argument("--only", nargs="+", help="question ids, e.g. en05 ro02")
    args = parser.parse_args()

    questions = [json.loads(line) for line in QUESTIONS.open(encoding="utf-8")]
    wanted = args.only or (None if args.all else list(ANSWER_DOCUMENT))
    if wanted:
        questions = [q for q in questions if q["id"] in wanted]

    print("Loading the search models (about a minute)...")
    answerer = Answerer(llm=NoLLM())
    found_now = found_before = checked = 0
    for q in questions:
        result = answerer.retrieve(q["question"])
        now = result["passages_scored"]
        before = limit_per_document(result["reranked"])
        print(f"\n== {q['id']}: {q['question']}")
        print(f"   scheme: {result['search_scheme']}")
        print("   NOW (scheme documents first):")
        for line in describe(now):
            print("     " + line)
        print("   BEFORE (score only):")
        for line in describe(before):
            print("     " + line)
        target = ANSWER_DOCUMENT.get(q["id"])
        if target:
            checked += 1
            in_now = any(c.get("doc_id") == target for c, _ in now)
            in_before = any(c.get("doc_id") == target for c, _ in before)
            found_now += in_now
            found_before += in_before
            print(f"   answer document {target}: now {'FOUND' if in_now else 'MISSING'}, "
                  f"before {'found' if in_before else 'missing'}")

    if checked:
        print(f"\nAnswer document in the top 5: now {found_now}/{checked}, before {found_before}/{checked}")


if __name__ == "__main__":
    main()
