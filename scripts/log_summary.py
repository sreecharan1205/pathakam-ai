"""
log_summary.py - a quick report of how the API has been used, read from the SQLite log.

HOW TO RUN (from the project folder, with (.venv) active):
    python scripts\\log_summary.py
    python scripts\\log_summary.py --db path\\to\\other.db

SHOWS: number of requests, refusal rate and reasons, cache hits, median and 95th percentile
response time, tokens used, thumbs up/down, and the most recent negative feedback.

Requirement covered: LOG-3.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # so "src" can be imported

from src.api.logging_db import DEFAULT_DB, LogDB  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Summarise the Pathakam AI request log.")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="SQLite log file")
    args = parser.parse_args()
    if not Path(args.db).exists():
        raise SystemExit(f"No log file at {args.db} yet. Start the API and ask a question first.")

    db = LogDB(args.db)
    print(json.dumps(db.summary(), indent=2, ensure_ascii=False))

    negative = db.conn.execute(
        "SELECT f.created_at, r.question_masked, r.answer, f.comment_masked "
        "FROM feedback f JOIN requests r ON r.request_id = f.request_id "
        "WHERE f.rating = 'down' ORDER BY f.created_at DESC LIMIT 5").fetchall()
    if negative:
        print("\nLatest thumbs-down answers:")
        for row in negative:
            print(f"- {row['created_at']}  Q: {row['question_masked'][:80]}")
            print(f"    A: {(row['answer'] or '')[:120]}")
            if row["comment_masked"]:
                print(f"    comment: {row['comment_masked'][:120]}")
    db.close()


if __name__ == "__main__":
    main()
