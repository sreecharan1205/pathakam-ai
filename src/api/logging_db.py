"""
logging_db.py - save every request, user feedback and cached answers in one SQLite file.

USED BY: src/api/main.py (and scripts/log_summary.py, which reads the same file).

WHERE: data/logs/pathakam.db (change with the PATHAKAM_DB environment variable). The file is
created automatically and is NOT committed to Git (".db" files are in .gitignore).

PRIVACY (NFR-3): only the MASKED question is stored (Aadhaar and phone numbers replaced by
answer.py before anything else happens), feedback comments are masked too, and no IP address
or other user identifier is ever written.

TABLES:
    requests  - one row per POST /ask (LOG-1): time, masked question, query type, retrieved
                chunk ids and scores, answer, refused or not, time per stage, tokens, provider
    feedback  - thumbs up/down linked to a request id (LOG-2)
    cache     - answers to questions asked before, so a repeated question costs no LLM tokens
                (LOG-4; Groq's free tier allows only ~65 questions a day)

Requirements covered: LOG-1, LOG-2, LOG-4, NFR-3.
"""
import hashlib
import json
import os
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_DB = Path(os.getenv("PATHAKAM_DB", "data/logs/pathakam.db"))
# Change this when the corpus, prompt or pipeline changes, so old cached answers are not reused.
CACHE_VERSION = "2026-12-02c"   # c: chat-style answers

SCHEMA = """
CREATE TABLE IF NOT EXISTS requests (
    request_id      TEXT PRIMARY KEY,
    created_at      TEXT NOT NULL,
    question_masked TEXT NOT NULL,
    answer_language TEXT,
    query_type      TEXT,
    scheme_filter   TEXT,
    retrieved       TEXT,          -- JSON: [{"chunk_id": ..., "score": ...}, ...]
    top_score       REAL,
    refused         INTEGER,       -- 1 = refused, 0 = answered
    refusal_reason  TEXT,
    answer          TEXT,
    citations       TEXT,          -- JSON list of cited chunk ids
    latency_ms      TEXT,          -- JSON: {"retrieve": ..., "rerank": ..., "total": ...}
    total_ms        INTEGER,
    tokens_input    INTEGER,
    tokens_output   INTEGER,
    provider        TEXT,
    model           TEXT,
    cache_hit       INTEGER DEFAULT 0,
    error           TEXT,
    conversation_id TEXT,          -- groups the questions of one chat
    standalone_question TEXT,      -- how a follow-up was understood
    history_turns   INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS feedback (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id      TEXT NOT NULL REFERENCES requests(request_id),
    created_at      TEXT NOT NULL,
    rating          TEXT NOT NULL CHECK (rating IN ('up', 'down')),
    comment_masked  TEXT
);
CREATE TABLE IF NOT EXISTS cache (
    cache_key       TEXT PRIMARY KEY,
    created_at      TEXT NOT NULL,
    response        TEXT NOT NULL  -- JSON of the answer fields shown to the user
);
"""

# columns added after the first version (2 Dec 2026: conversations)
NEW_COLUMNS = {"conversation_id": "TEXT", "standalone_question": "TEXT", "history_turns": "INTEGER DEFAULT 0"}

# Fields of an answer that are cached and re-sent for a repeated question
CACHED_FIELDS = ("query_type", "answer_language", "refused", "refusal_reason", "answer",
                 "citations", "disclaimer", "retrieved", "top_score", "scheme_filter", "topic_scheme")
# Refusals for these reasons are temporary, so they are never cached
NOT_CACHED_REASONS = {"llm_unavailable", "error"}


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def cache_key(question_masked: str, language: str, scheme: str | None) -> str:
    """Same question (ignoring case and extra spaces) + same options = same key."""
    normalised = " ".join(question_masked.lower().split())
    raw = f"{CACHE_VERSION}|{language}|{scheme or ''}|{normalised}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class LogDB:
    """A small wrapper around one SQLite file. Safe to use from FastAPI's worker threads."""

    def __init__(self, path: Path | str = DEFAULT_DB):
        self.path = Path(path)
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.Lock()            # one write at a time
        with self.lock:
            self.conn.executescript(SCHEMA)
            self._add_missing_columns()
            self.conn.commit()

    def _add_missing_columns(self) -> None:
        """A log file made by an older version lacks the newer columns: add them (data is kept)."""
        existing = {row[1] for row in self.conn.execute("PRAGMA table_info(requests)")}
        for column, kind in NEW_COLUMNS.items():
            if column not in existing:
                self.conn.execute(f"ALTER TABLE requests ADD COLUMN {column} {kind}")

    # ---------- requests (LOG-1) ----------
    def log_request(self, result: dict, cache_hit: bool = False) -> None:
        """Save one answer (or refusal) as returned by Answerer.answer()."""
        latency = result.get("latency_ms", {})
        tokens = result.get("tokens") or {}
        row = {
            "request_id": result["request_id"],
            "created_at": now(),
            "question_masked": result.get("question_masked", ""),
            "answer_language": result.get("answer_language"),
            "query_type": result.get("query_type"),
            "scheme_filter": result.get("scheme_filter"),
            "retrieved": json.dumps(result.get("retrieved", []), ensure_ascii=False),
            "top_score": result.get("top_score"),
            "refused": int(bool(result.get("refused"))),
            "refusal_reason": result.get("refusal_reason"),
            "answer": result.get("answer", ""),
            "citations": json.dumps([c["chunk_id"] for c in result.get("citations", [])]),
            "latency_ms": json.dumps(latency),
            "total_ms": latency.get("total"),
            "tokens_input": tokens.get("input", 0) + (result.get("rewrite_tokens") or {}).get("input", 0),
            "tokens_output": tokens.get("output", 0) + (result.get("rewrite_tokens") or {}).get("output", 0),
            "provider": result.get("provider"),
            "model": result.get("model"),
            "cache_hit": int(cache_hit),
            "error": result.get("error"),
            "conversation_id": result.get("conversation_id"),
            "standalone_question": result.get("standalone_question"),
            "history_turns": result.get("history_turns", 0),
        }
        columns = ", ".join(row)
        marks = ", ".join("?" * len(row))
        with self.lock:
            self.conn.execute(f"INSERT INTO requests ({columns}) VALUES ({marks})", tuple(row.values()))
            self.conn.commit()

    def request_exists(self, request_id: str) -> bool:
        with self.lock:
            found = self.conn.execute("SELECT 1 FROM requests WHERE request_id = ?", (request_id,))
            return found.fetchone() is not None

    # ---------- feedback (LOG-2) ----------
    def save_feedback(self, request_id: str, rating: str, comment_masked: str | None) -> None:
        with self.lock:
            self.conn.execute(
                "INSERT INTO feedback (request_id, created_at, rating, comment_masked) VALUES (?, ?, ?, ?)",
                (request_id, now(), rating, comment_masked),
            )
            self.conn.commit()

    # ---------- cache (LOG-4) ----------
    def get_cached(self, key: str) -> dict | None:
        with self.lock:
            row = self.conn.execute("SELECT response FROM cache WHERE cache_key = ?", (key,)).fetchone()
        return json.loads(row["response"]) if row else None

    def save_cached(self, key: str, result: dict) -> None:
        if result.get("refusal_reason") in NOT_CACHED_REASONS:
            return
        response = {field: result.get(field) for field in CACHED_FIELDS}
        with self.lock:
            self.conn.execute("INSERT OR REPLACE INTO cache VALUES (?, ?, ?)",
                              (key, now(), json.dumps(response, ensure_ascii=False)))
            self.conn.commit()

    # ---------- summary (LOG-3, used by scripts/log_summary.py) ----------
    def summary(self) -> dict:
        """Requests, refusal rate, cache hits, median latency and negative feedback."""
        with self.lock:
            rows = self.conn.execute(
                "SELECT refused, refusal_reason, total_ms, cache_hit, tokens_input, tokens_output, provider "
                "FROM requests").fetchall()
            ratings = self.conn.execute("SELECT rating, COUNT(*) AS n FROM feedback GROUP BY rating").fetchall()
        total = len(rows)
        latencies = sorted(r["total_ms"] for r in rows if r["total_ms"] is not None and not r["cache_hit"])
        reasons: dict[str, int] = {}
        for r in rows:
            if r["refused"]:
                reasons[r["refusal_reason"]] = reasons.get(r["refusal_reason"], 0) + 1
        return {
            "requests": total,
            "refused": sum(r["refused"] for r in rows),
            "refusal_rate": round(sum(r["refused"] for r in rows) / total, 3) if total else 0.0,
            "refusal_reasons": reasons,
            "cache_hits": sum(r["cache_hit"] for r in rows),
            "median_latency_ms": latencies[len(latencies) // 2] if latencies else None,
            "p95_latency_ms": latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))] if latencies else None,
            "tokens_input": sum(r["tokens_input"] or 0 for r in rows),
            "tokens_output": sum(r["tokens_output"] or 0 for r in rows),
            "feedback": {r["rating"]: r["n"] for r in ratings},
        }

    def close(self) -> None:
        self.conn.close()
