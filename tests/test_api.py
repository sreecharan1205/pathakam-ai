"""
Tests for the web API (src/api). They use a FAKE answerer, so no models, index or API keys are
needed and they run in about a second:   python -m pytest -q tests/test_api.py
"""
from fastapi.testclient import TestClient

from src.api.logging_db import LogDB
from src.api.main import RateLimiter, create_app

CHUNKS = [
    {"chunk_id": "pmkisan_faq_p01_c01", "doc_id": "pmkisan_faq", "title": "PM-KISAN FAQ", "page": 1,
     "published": "2020-02-01", "source_url": "https://pmkisan.gov.in", "scheme": "PM-KISAN",
     "language": "en", "section": "", "text": "Rs.6,000 per year in three instalments of Rs.2,000."},
    {"chunk_id": "budget_p10_c01", "doc_id": "budget", "title": "Budget Speech", "page": 10,
     "published": "2026-03-01", "source_url": "", "scheme": "Multiple", "language": "te",
     "section": "", "text": "..."},
]


class FakeAnswerer:
    """Answers every question the same way and counts calls, like Answerer.answer()."""

    def __init__(self, refusal_reason=None, crash=False):
        self.calls, self.refusal_reason, self.crash = 0, refusal_reason, crash
        self.histories = []

    def answer(self, question, language="auto", scheme=None, history=None):
        self.calls += 1
        self.histories.append(history)
        if self.crash:
            raise RuntimeError("model exploded")
        refused = self.refusal_reason is not None
        return {
            "request_id": f"req{self.calls:05d}xyz", "question_masked": question, "query_type": "english",
            "answer_language": "en", "scheme_filter": scheme or "PM-KISAN",
            "standalone_question": "Who is eligible for PM-KISAN?" if history else question, "retrieved": [{"chunk_id": "pmkisan_faq_p01_c01", "score": 0.9}],
            "top_score": 0.9, "refused": refused, "refusal_reason": self.refusal_reason,
            "answer": "Refused." if refused else "PM-KISAN gives Rs.6,000 a year [1].",
            "citations": [] if refused else [{"n": 1, "chunk_id": "pmkisan_faq_p01_c01", "doc_title": "PM-KISAN FAQ",
                                              "page": 1, "published": "2020-02-01", "source_url": "https://pmkisan.gov.in"}],
            "disclaimer": "This is not official advice.", "provider": "groq", "model": "fake",
            "tokens": {"input": 2500, "output": 400},
            "latency_ms": {"retrieve": 400, "rerank": 900, "generate": 1500, "verify": 1, "total": 2801},
        }


def make_client(answerer=None, limiter=None):
    app = create_app(answerer=answerer or FakeAnswerer(), db=LogDB(":memory:"), chunks=CHUNKS,
                     limiter=limiter or RateLimiter(100, 100, 100))
    return TestClient(app)


def test_ask_returns_answer_with_citations_and_logs_it():
    with make_client() as client:
        response = client.post("/ask", json={"question": "How much does PM-KISAN give?"})
        assert response.status_code == 200
        body = response.json()
        assert body["refused"] is False and body["citations"][0]["n"] == 1
        assert body["latency_ms"]["total"] == 2801 and body["cache_hit"] is False
        assert client.post("/feedback", json={"request_id": body["request_id"], "rating": "up"}).status_code == 200


def test_repeated_question_is_answered_from_the_cache():
    answerer = FakeAnswerer()
    with make_client(answerer) as client:
        first = client.post("/ask", json={"question": "How much does PM-KISAN give?"}).json()
        second = client.post("/ask", json={"question": "  how much does PM-KISAN   give? "}).json()
        assert answerer.calls == 1                         # the LLM pipeline ran only once
        assert second["cache_hit"] is True and second["answer"] == first["answer"]
        assert second["request_id"] != first["request_id"]  # feedback can still target each answer


def test_bad_questions_get_friendly_errors():
    with make_client() as client:
        empty = client.post("/ask", json={"question": "   "})
        assert empty.status_code == 400 and empty.json()["error"] == "invalid_question"
        long = client.post("/ask", json={"question": "a" * 600})
        assert long.status_code == 400 and "500 characters" in long.json()["message"]
        wrong_language = client.post("/ask", json={"question": "hi", "answer_language": "hindi"})
        assert wrong_language.status_code == 422 and wrong_language.json()["error"] == "invalid_request"
        unknown_scheme = client.post("/ask", json={"question": "amount?", "scheme": "Amma Vodi"})
        assert unknown_scheme.status_code == 400


def test_llm_failure_is_503_and_is_not_cached():
    answerer = FakeAnswerer(refusal_reason="llm_unavailable")
    with make_client(answerer) as client:
        for _ in range(2):
            response = client.post("/ask", json={"question": "PM-KISAN amount?"})
            assert response.status_code == 503 and response.json()["error"] == "llm_unavailable"
        assert answerer.calls == 2                         # not cached: tried again


def test_crash_inside_the_pipeline_becomes_a_friendly_500():
    with make_client(FakeAnswerer(crash=True)) as client:
        response = client.post("/ask", json={"question": "PM-KISAN amount?"})
        assert response.status_code == 500 and response.json()["error"] == "internal_error"


def test_rate_limit_per_user():
    with make_client(limiter=RateLimiter(per_minute=2, per_day=10, server_per_day=100)) as client:
        codes = [client.post("/ask", json={"question": f"question {i}"}).status_code for i in range(3)]
        assert codes == [200, 200, 429]


def test_aadhaar_and_phone_are_masked_in_the_log():
    db = LogDB(":memory:")
    app = create_app(answerer=FakeAnswerer(), db=db, chunks=CHUNKS, limiter=RateLimiter(100, 100, 100))
    with TestClient(app) as client:
        client.post("/ask", json={"question": "My Aadhaar is 1234 5678 9012, phone 9876543210. Eligible?"})
        rid = db.conn.execute("SELECT request_id FROM requests").fetchone()["request_id"]
        client.post("/feedback", json={"request_id": rid, "rating": "down", "comment": "call me 9876543210"})
        rows = db.conn.execute("SELECT * FROM requests").fetchall() + db.conn.execute("SELECT * FROM feedback").fetchall()
        stored = " ".join(str(value) for row in rows for value in tuple(row))
        assert "9876543210" not in stored and "1234 5678 9012" not in stored
        assert "[AADHAAR]" in stored and "[PHONE]" in stored


def test_feedback_for_unknown_request_is_404():
    with make_client() as client:
        response = client.post("/feedback", json={"request_id": "doesnotexist", "rating": "down"})
        assert response.status_code == 404


def test_chunks_schemes_and_health():
    with make_client() as client:
        chunk = client.get("/chunks/pmkisan_faq_p01_c01").json()
        assert chunk["page"] == 1 and chunk["doc_title"] == "PM-KISAN FAQ"
        assert client.get("/chunks/nope").status_code == 404
        schemes = client.get("/schemes").json()["schemes"]
        assert [s["name"] for s in schemes] == ["PM-KISAN"]        # "Multiple" is not offered
        health = client.get("/health").json()
        assert health["status"] == "ok" and health["chunks"] == 2


def test_a_logging_failure_does_not_cost_the_user_the_answer():
    db = LogDB(":memory:")
    db.log_request = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("disk full"))
    app = create_app(answerer=FakeAnswerer(), db=db, chunks=CHUNKS, limiter=RateLimiter(100, 100, 100))
    with TestClient(app) as client:
        response = client.post("/ask", json={"question": "PM-KISAN amount?"})
        assert response.status_code == 200 and response.json()["refused"] is False


HISTORY = [{"role": "user", "content": "PM-KISAN amount?"},
           {"role": "assistant", "content": "Rs.6,000 a year [1].", "language": "en"}]


def test_history_is_passed_on_and_follow_ups_are_never_cached():
    answerer = FakeAnswerer()
    with make_client(answerer) as client:
        for _ in range(2):
            body = client.post("/ask", json={"question": "Who is eligible?", "history": HISTORY,
                                             "conversation_id": "chat-1"}).json()
        assert answerer.calls == 2                       # asked twice, answered twice (no cache)
        assert answerer.histories[0][0] == {"role": "user", "content": "PM-KISAN amount?", "language": None}
        assert body["standalone_question"] == "Who is eligible for PM-KISAN?"
        assert body["topic_scheme"] == "PM-KISAN" and body["cache_hit"] is False


def test_an_old_log_file_gets_the_new_columns(tmp_path):
    import sqlite3
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE requests (request_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, "
                "question_masked TEXT NOT NULL, answer_language TEXT, query_type TEXT, scheme_filter TEXT, "
                "retrieved TEXT, top_score REAL, refused INTEGER, refusal_reason TEXT, answer TEXT, citations TEXT, "
                "latency_ms TEXT, total_ms INTEGER, tokens_input INTEGER, tokens_output INTEGER, provider TEXT, "
                "model TEXT, cache_hit INTEGER DEFAULT 0, error TEXT)")
    old.execute("INSERT INTO requests (request_id, created_at, question_masked) VALUES ('old1', 'x', 'q')")
    old.commit()
    old.close()
    db = LogDB(path)
    db.log_request({"request_id": "new1", "question_masked": "q2", "conversation_id": "chat-9",
                    "standalone_question": "Who is eligible for PM-KISAN?", "history_turns": 2})
    rows = db.conn.execute("SELECT request_id, conversation_id FROM requests ORDER BY request_id").fetchall()
    assert [tuple(r) for r in rows] == [("new1", "chat-9"), ("old1", None)]   # old data kept

