"""
schemas.py - the shapes of the data going in and out of the API (Pydantic models).

USED BY: src/api/main.py. FastAPI checks every request against these models, rejects bad input
with a clear message, and shows them in the interactive docs at http://localhost:8000/docs.

Requirement covered: API-1 (typed request and response models), section 12 of the requirements.
"""
from typing import Literal

from pydantic import BaseModel, Field


class HistoryItem(BaseModel):
    """One earlier message in the conversation (sent by the website with every question)."""
    role: Literal["user", "assistant"]
    content: str = Field(..., max_length=4000)
    language: str | None = Field(None, description="for assistant messages: te, te_latn or en")


class AskRequest(BaseModel):
    """POST /ask - a question from the user, with the conversation so far (optional)."""
    question: str = Field(..., max_length=2000, examples=["PM-KISAN lo enta dabbu vastundi?"],
                          description="Telugu, English, romanized Telugu or mixed (max 500 characters "
                                      "are answered; longer gets a friendly error)")
    answer_language: Literal["auto", "te", "te_latn", "en"] = Field(
        "auto", description="auto = the same form as the question: Telugu script, Telugu in English "
                            "letters (te_latn) or English")
    scheme: str | None = Field(None, description="optional scheme filter, as listed by GET /schemes")
    history: list[HistoryItem] = Field(default_factory=list, max_length=12,
                                       description="earlier turns, oldest first; the last 3 exchanges are used")
    conversation_id: str | None = Field(None, max_length=64, description="groups the questions of one chat in the log")


class Citation(BaseModel):
    n: int = Field(..., description="the number used in the answer, e.g. 1 for [1]")
    chunk_id: str
    doc_title: str
    page: int
    published: str = ""
    source_url: str = ""


class AskResponse(BaseModel):
    """POST /ask - the answer (or a polite refusal) with its sources."""
    request_id: str = Field(..., description="send this back with POST /feedback")
    query_type: str = Field(..., description="english, telugu, romanized_telugu or code_mixed")
    answer_language: str
    refused: bool = Field(..., description="true when the documents do not support an answer")
    refusal_reason: str | None = None
    answer: str
    citations: list[Citation] = []
    disclaimer: str
    latency_ms: dict[str, int] = Field(..., description="time per stage and total, in milliseconds")
    cache_hit: bool = Field(False, description="true when the same question was answered before")
    standalone_question: str | None = Field(None, description="how a follow-up was understood, e.g. "
                                                              "'evaru arhulu?' -> 'Who is eligible for PM-KISAN?'")
    topic_scheme: str | None = Field(None, description="the scheme the answer is about, if one was recognised")


class ChunkResponse(BaseModel):
    """GET /chunks/{chunk_id} - the cited passage, to show when a citation is clicked."""
    chunk_id: str
    text: str
    doc_title: str
    page: int
    published: str = ""
    source_url: str = ""
    scheme: str
    language: str


class FeedbackRequest(BaseModel):
    """POST /feedback - thumbs up or down for one answer."""
    request_id: str = Field(..., min_length=8, max_length=64)
    rating: Literal["up", "down"]
    comment: str | None = Field(None, max_length=1000)


class FeedbackResponse(BaseModel):
    status: Literal["saved"] = "saved"


class SchemeInfo(BaseModel):
    name: str
    documents: int
    chunks: int


class SchemesResponse(BaseModel):
    """GET /schemes - the values allowed in the scheme filter."""
    schemes: list[SchemeInfo]


class HealthResponse(BaseModel):
    """GET /health - is the server up, and what is it running?"""
    status: Literal["ok", "loading"]
    chunks: int = Field(..., description="passages in the index")
    documents: int
    embedding_model: str
    reranker_model: str
    llm_providers: list[str]


class ErrorResponse(BaseModel):
    """Every error has a short code for programs and a friendly message for people (API-2)."""
    error: str = Field(..., examples=["invalid_question", "rate_limited", "llm_unavailable"])
    message: str
