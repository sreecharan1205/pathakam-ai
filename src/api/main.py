"""
main.py - the web API (FastAPI). The React app and anyone else talk to Pathakam AI through it.

HOW TO RUN (from the project folder, with (.venv) active):
    uvicorn src.api.main:app --port 8000
    Then open http://localhost:8000/docs in a browser: every endpoint can be tried there.
    Starting takes about a minute (the search models are loaded once, at start-up).
    Stop it with Ctrl + C.

ENDPOINTS (section 12 of the requirements):
    POST /ask              question -> answer with citations, or a polite refusal
    GET  /chunks/{id}      the full passage behind a citation
    POST /feedback         thumbs up / down for an answer (linked to its request_id)
    GET  /schemes          scheme names for the filter dropdown
    GET  /health           is it running, how big is the index, which models

PROTECTION FOR A FREE, PUBLIC SERVER:
    - Rate limits per user (RATE_PER_MINUTE, RATE_PER_DAY) and for the whole server
      (SERVER_PER_DAY). Groq's free tier allows ~65 questions a day, so this stops one visitor
      from using up everyone's quota. Users are told politely when to try again.
    - Repeated questions are answered from the cache (no LLM tokens used).
    - Only one question is processed at a time (the models and the local index are shared).
    - Every error returns {"error": code, "message": friendly text}; the server never crashes.

SETTINGS (environment variables; all optional):
    ALLOWED_ORIGINS   web addresses allowed to call the API from a browser, comma-separated
                      (default: the local React dev server http://localhost:5173)
    RATE_PER_MINUTE, RATE_PER_DAY, SERVER_PER_DAY   the limits above
    PATHAKAM_DB       where the SQLite log is kept (default data/logs/pathakam.db)

Requirements covered: API-1..4, LOG-1, LOG-2, LOG-4, NFR-3, NFR-4, NFR-5.
"""
import hashlib
import os
import threading
import time
import traceback
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src.api.logging_db import LogDB, cache_key
from src.api.schemas import (
    AskRequest,
    AskResponse,
    ChunkResponse,
    ErrorResponse,
    FeedbackRequest,
    FeedbackResponse,
    HealthResponse,
    SchemeInfo,
    SchemesResponse,
)
from src.generate.answer import InvalidQuestion, mask_personal_info, validate_question
from src.retrieve.text_utils import load_chunks

RATE_PER_MINUTE = int(os.getenv("RATE_PER_MINUTE", "5"))
RATE_PER_DAY = int(os.getenv("RATE_PER_DAY", "40"))
SERVER_PER_DAY = int(os.getenv("SERVER_PER_DAY", "300"))
ALLOWED_ORIGINS = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",") if o.strip()]
FRONTEND_DIR = Path("frontend/dist")      # the built React app, if present, is served at "/"
ALL_SCHEMES = "Multiple"

MESSAGES = {
    "rate_limited_minute": "You are asking very quickly. Please wait a minute and try again.",
    "rate_limited_day": "You have reached today's question limit for this free demo. Please come back tomorrow.",
    "server_limit": "The free demo has answered its daily maximum of questions. Please come back tomorrow.",
    "llm_unavailable": ("The answering service is busy or has reached its free usage limit. "
                        "Please try again in a few minutes."),
    "internal_error": "Something went wrong on our side. Please try again.",
}


class RateLimiter:
    """Counts questions per user (by a hash of the IP address, kept only in memory) and in total.
    Nothing here is written to disk, so no user identifier is stored (NFR-3)."""

    def __init__(self, per_minute: int, per_day: int, server_per_day: int):
        self.per_minute, self.per_day, self.server_per_day = per_minute, per_day, server_per_day
        self.recent: dict[str, deque] = defaultdict(deque)      # user -> times in the last minute
        self.daily: dict[str, int] = defaultdict(int)           # user -> questions today
        self.server_today = 0
        self.day = time.strftime("%Y-%m-%d")
        self.lock = threading.Lock()

    def check(self, user: str) -> str | None:
        """Return None if allowed (and count it), else the reason it is not allowed."""
        with self.lock:
            today = time.strftime("%Y-%m-%d")
            if today != self.day:                                # a new day: reset the counters
                self.day, self.server_today = today, 0
                self.daily.clear()
            now = time.time()
            recent = self.recent[user]
            while recent and now - recent[0] > 60:
                recent.popleft()
            if self.server_today >= self.server_per_day:
                return "server_limit"
            if self.daily[user] >= self.per_day:
                return "rate_limited_day"
            if len(recent) >= self.per_minute:
                return "rate_limited_minute"
            recent.append(now)
            self.daily[user] += 1
            self.server_today += 1
            return None


def client_id(request: Request) -> str:
    """Who is asking, for rate limiting only: a hash of the IP (behind a proxy, the first
    X-Forwarded-For address). Never stored on disk."""
    forwarded = request.headers.get("x-forwarded-for", "")
    ip = forwarded.split(",")[0].strip() or (request.client.host if request.client else "unknown")
    return hashlib.sha256(ip.encode()).hexdigest()[:16]


def safe_log(db: LogDB, result: dict, cache_hit: bool = False) -> None:
    """Write to the log, but never let a logging problem cost the user their answer (NFR-5)."""
    try:
        db.log_request(result, cache_hit=cache_hit)
    except Exception:
        traceback.print_exc()


def error(status: int, code: str, message: str | None = None) -> JSONResponse:
    body = ErrorResponse(error=code, message=message or MESSAGES.get(code, code))
    return JSONResponse(status_code=status, content=body.model_dump())


def create_app(answerer=None, db: LogDB | None = None, chunks: list[dict] | None = None,
               limiter: RateLimiter | None = None) -> FastAPI:
    """Build the app. Tests pass small fake parts; normally everything is loaded at start-up."""
    state: dict = {"answerer": answerer, "db": db, "chunks": chunks}
    answer_lock = threading.Lock()
    limiter = limiter or RateLimiter(RATE_PER_MINUTE, RATE_PER_DAY, SERVER_PER_DAY)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if state["chunks"] is None:
            state["chunks"] = load_chunks()
        if state["db"] is None:
            state["db"] = LogDB()
        if state["answerer"] is None:
            from src.generate.answer import Answerer     # loads the models (about a minute)
            state["answerer"] = Answerer()
        state["by_id"] = {c["chunk_id"]: c for c in state["chunks"]}
        state["schemes"] = sorted({c["scheme"] for c in state["chunks"]})
        yield
        search = getattr(state["answerer"], "search", None)
        if search is not None and hasattr(search, "close"):
            search.close()                                # release the Qdrant folder
        state["db"].close()

    app = FastAPI(
        title="Pathakam AI",
        description="Telugu-English answers about welfare schemes, with page-level citations.",
        version="1.0",
        lifespan=lifespan,
    )
    app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_methods=["GET", "POST"],
                       allow_headers=["Content-Type"])

    # ---------- errors: always JSON with a friendly message (API-2, NFR-5) ----------
    @app.exception_handler(RequestValidationError)
    async def bad_request(request: Request, exc: RequestValidationError):
        first = exc.errors()[0] if exc.errors() else {}
        field = ".".join(str(p) for p in first.get("loc", [])[1:]) or "request"
        return error(422, "invalid_request", f"Please check '{field}': {first.get('msg', 'invalid value')}.")

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception):
        traceback.print_exc()                             # full details in the server window only
        return error(500, "internal_error")

    # ---------- POST /ask ----------
    @app.post("/ask", response_model=AskResponse,
              responses={400: {"model": ErrorResponse}, 429: {"model": ErrorResponse},
                         503: {"model": ErrorResponse}})
    def ask(body: AskRequest, request: Request):
        try:
            question = validate_question(body.question)
        except InvalidQuestion as exc:
            return error(400, "invalid_question", str(exc))
        if body.scheme and body.scheme not in state["schemes"]:
            return error(400, "unknown_scheme", "Please choose a scheme from the list (GET /schemes).")
        refusal = limiter.check(client_id(request))
        if refusal:
            return error(429, refusal)

        db: LogDB = state["db"]
        masked = mask_personal_info(question)
        history = [h.model_dump() for h in body.history]
        key = cache_key(masked, body.answer_language, body.scheme)
        start = time.time()

        # a follow-up ("evaru arhulu?") means different things in different chats: never cached
        cached = None if history else db.get_cached(key)
        if cached:                                        # LOG-4: same question asked before
            result = {**cached, "request_id": uuid.uuid4().hex, "question_masked": masked,
                      "conversation_id": body.conversation_id,
                      "latency_ms": {"total": int((time.time() - start) * 1000)}}
            safe_log(db, result, cache_hit=True)
            return AskResponse(**result, cache_hit=True)

        with answer_lock:                                 # one question at a time
            try:
                # the MASKED question goes on: Aadhaar/phone numbers never reach the LLM or the log
                result = state["answerer"].answer(masked, body.answer_language, body.scheme, history=history)
            except InvalidQuestion as exc:
                return error(400, "invalid_question", str(exc))
            except Exception as exc:                      # log it, then a friendly 500
                traceback.print_exc()
                safe_log(db, {"request_id": uuid.uuid4().hex, "question_masked": masked,
                              "conversation_id": body.conversation_id,
                                "refused": True, "refusal_reason": "error",
                                "error": f"{type(exc).__name__}: {exc}"})
                return error(500, "internal_error")

        result["question_masked"] = masked
        result["conversation_id"] = body.conversation_id
        result["topic_scheme"] = (result.get("topic_scheme") or result.get("scheme_filter")
                                  or (result.get("about_schemes") or [None])[0])
        safe_log(db, result)
        if result.get("refusal_reason") == "llm_unavailable":
            return error(503, "llm_unavailable")
        if not history:
            db.save_cached(key, result)
        return AskResponse(**result)

    # ---------- GET /chunks/{chunk_id} ----------
    @app.get("/chunks/{chunk_id}", response_model=ChunkResponse, responses={404: {"model": ErrorResponse}})
    def get_chunk(chunk_id: str):
        chunk = state["by_id"].get(chunk_id)
        if chunk is None:
            return error(404, "chunk_not_found", f"No passage with id '{chunk_id}'.")
        return ChunkResponse(chunk_id=chunk["chunk_id"], text=chunk["text"], doc_title=chunk["title"],
                             page=chunk["page"], published=chunk.get("published") or "",
                             source_url=chunk.get("source_url") or "", scheme=chunk["scheme"],
                             language=chunk["language"])

    # ---------- POST /feedback ----------
    @app.post("/feedback", response_model=FeedbackResponse, responses={404: {"model": ErrorResponse}})
    def feedback(body: FeedbackRequest):
        db: LogDB = state["db"]
        if not db.request_exists(body.request_id):
            return error(404, "request_not_found", "This answer was not found; feedback was not saved.")
        comment = mask_personal_info(body.comment.strip()) if body.comment else None
        db.save_feedback(body.request_id, body.rating, comment or None)
        return FeedbackResponse()

    # ---------- GET /schemes ----------
    @app.get("/schemes", response_model=SchemesResponse)
    def schemes():
        docs, counts = defaultdict(set), defaultdict(int)
        for c in state["chunks"]:
            docs[c["scheme"]].add(c["doc_id"])
            counts[c["scheme"]] += 1
        return SchemesResponse(schemes=[
            SchemeInfo(name=name, documents=len(docs[name]), chunks=counts[name])
            for name in sorted(docs) if name != ALL_SCHEMES     # budget speeches are not a scheme
        ])

    # ---------- GET /health ----------
    @app.get("/health", response_model=HealthResponse)
    def health():
        from src.generate.llm import PROVIDERS
        from src.retrieve.dense import DEFAULT_MODEL, MODELS
        from src.retrieve.rerank import DEFAULT_RERANKER, RERANKERS
        answerer = state["answerer"]
        llm = getattr(answerer, "llm", None)
        providers = [f"{name}: {PROVIDERS[name]['model']}" for name in getattr(llm, "clients", {})
                     if name in PROVIDERS]
        return HealthResponse(
            status="ok" if answerer is not None else "loading",
            chunks=len(state["chunks"]),
            documents=len({c["doc_id"] for c in state["chunks"]}),
            embedding_model=MODELS[DEFAULT_MODEL]["name"],
            reranker_model=RERANKERS[DEFAULT_RERANKER],
            llm_providers=providers,
        )

    # ---------- the React app (after "npm run build"), if it exists ----------
    if FRONTEND_DIR.exists():
        from fastapi.staticfiles import StaticFiles
        app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
    else:
        @app.get("/", include_in_schema=False)
        def home():
            return {"name": "Pathakam AI", "docs": "/docs", "health": "/health"}

    return app


app = create_app()
