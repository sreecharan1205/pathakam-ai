"""
conversation.py - lets Pathakam hold a conversation: follow-up questions and answers to its own
questions ("How old are you?" -> "62") are understood in the context of what was said before.

USED BY: answer.py. The website sends the last few turns with every question (the server keeps
no memory between requests, so it stays simple and private).

HOW IT WORKS:
    1. tidy_history()     keep the last MAX_TURNS exchanges, mask phone/Aadhaar numbers, remove
                          citation markers, shorten long answers
    2. rewrite_question() turn the latest message into ONE standalone question that search can
                          use, e.g. after a PM-KISAN answer:
                              "evaru arhulu?"          -> "Who is eligible for PM-KISAN?"
                              "62, I am a widow"       -> "Can a 62 year old widow get an Aasara pension?"
                          It uses the small, fast helper model (llm.quick). If that fails, a simple
                          backup joins the previous question and the new message.
    3. carry_language()   a reply like "yes" or "62" says nothing about the language, so the
                          answer stays in the language of the conversation

Requirement: goes beyond QRY-1..5 (multi-turn conversation); see docs/failure_analysis.md and the
README Decisions table.
"""
import re

from src.generate.llm import LLMUnavailable

MAX_TURNS = 3                  # exchanges (question + answer) remembered
MAX_CHARS_PER_MESSAGE = 1200   # long answers are shortened before being sent to the LLM
MAX_STANDALONE_CHARS = 400
CITATION = re.compile(r"\s*\[\d{1,2}\]")
PHONE = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{9}(?!\d)")
AADHAAR = re.compile(r"(?<!\d)\d{4}\s?\d{4}\s?\d{4}(?!\d)")

REWRITE_PROMPT = """You turn the user's LATEST message in a conversation about Indian government
welfare schemes into ONE standalone question that can be used to search the scheme documents.

- Use the conversation to fill in what the latest message refers to: the scheme it is about, and
  any personal details the user has given (age, land, income, caste category, widow, disability,
  job, family).
- If the latest message answers a question the assistant asked (like "62" or "yes, I am a widow"),
  combine it with what was being asked.
- If the latest message is already a complete question about a new topic, keep its meaning
  unchanged and do NOT add details from the earlier conversation.
- Write the question in English. Output ONLY the question, nothing else."""


def mask(text: str) -> str:
    return PHONE.sub("[PHONE]", AADHAAR.sub("[AADHAAR]", text))


def tidy_history(history: list[dict] | None) -> list[dict]:
    """Last MAX_TURNS exchanges as [{"role": "user"|"assistant", "content": ..., "language": ...}]."""
    tidy = []
    for item in (history or [])[-MAX_TURNS * 2:]:
        role = item.get("role")
        content = CITATION.sub("", str(item.get("content") or "")).replace("**", "").strip()
        if role not in ("user", "assistant") or not content:
            continue
        if len(content) > MAX_CHARS_PER_MESSAGE:
            content = content[:MAX_CHARS_PER_MESSAGE].rsplit(" ", 1)[0] + " ..."
        tidy.append({"role": role, "content": mask(content), "language": item.get("language")})
    return tidy


def format_history(history: list[dict]) -> str:
    names = {"user": "User", "assistant": "Assistant"}
    return "\n".join(f"{names[h['role']]}: {h['content']}" for h in history)


def fallback_question(history: list[dict], question: str) -> str:
    """Backup when the helper model is not available: the last user question + the new message."""
    previous = next((h["content"] for h in reversed(history) if h["role"] == "user"), "")
    return f"{previous} {question}".strip()


def rewrite_question(llm, history: list[dict], question: str) -> tuple[str, str, dict]:
    """Return (standalone question, how it was made: "none" | "llm" | "fallback", token counts)."""
    if not history:
        return question, "none", {}
    messages = [
        {"role": "system", "content": REWRITE_PROMPT},
        {"role": "user", "content": f"CONVERSATION:\n{format_history(history)}\n\nLATEST MESSAGE:\n{question}"},
    ]
    try:
        reply = llm.quick(messages)
    except (LLMUnavailable, AttributeError):
        return fallback_question(history, question), "fallback", {}
    standalone = " ".join(reply.text.split()).strip().strip('"')
    if not standalone or len(standalone) > MAX_STANDALONE_CHARS:
        return fallback_question(history, question), "fallback", {}
    return standalone, "llm", {"input": reply.input_tokens, "output": reply.output_tokens}


# replies that say nothing about the language: "yes", "no", "ok", "62", "2 acres", "62 years"
SHORT_REPLY = re.compile(r"^\s*(?:yes|no|ok|okay|yeah|sure|\d[\d.,]*\s*(?:years?|yrs|acres?)?)[\s.!,]*$",
                         re.IGNORECASE)


def carry_language(question: str, detected: str, history: list[dict]) -> str:
    """Keep the conversation's language when the new message is too short to tell (e.g. "62")."""
    last = next((h.get("language") for h in reversed(history) if h["role"] == "assistant"), None)
    if last and detected == "en" and SHORT_REPLY.match(question):
        return last
    return detected
