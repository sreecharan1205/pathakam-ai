"""
streamlit_app.py - the free public demo of Pathakam AI, for Streamlit Community Cloud.

It is the same chat as the React app (frontend/), with the same Python pipeline behind it
(src/generate/answer.py): hybrid search, reranking, the LLM, the citation check and the
multi-turn conversation. Only the screen is drawn by Streamlit instead of React, so the whole
thing runs as ONE free Python app with no separate server.

RUN IT ON YOUR LAPTOP (from the project folder, with (.venv) active):
    pip install streamlit
    streamlit run demo/streamlit_app.py
    (it opens http://localhost:8501; stop it with Ctrl + C)

DIFFERENCES FROM THE LOCAL SET-UP, to fit Streamlit's free machine (about 2.7 GB of memory):
    - Search model: multilingual-e5-small instead of bge-m3 (PATHAKAM_EMBEDDING_MODEL).
      Its vectors are computed once on Colab (scripts/colab_embed.py) and committed in
      data/index/embeddings_e5-small.jsonl, so the free machine never embeds the documents.
    - The search index and the log live in /tmp (rebuilt in seconds when the app restarts).

SETTINGS: on Streamlit Cloud, in the app's "Secrets" box (same names as in .env):
    GROQ_API_KEY = "..."
    SARVAM_API_KEY = "..."
On your laptop the .env file is used, as everywhere else in the project.
"""
import hashlib
import html
import os
import re
import sys
import threading
import time
import uuid
from collections import defaultdict, deque
from pathlib import Path

import streamlit as st

# ---------- set-up that must happen BEFORE the project code is imported ----------
ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)                                    # the project reads data/... relative to its folder
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SECRET_NAMES = ("GROQ_API_KEY", "SARVAM_API_KEY", "GROQ_MODEL", "SARVAM_MODEL",
                "LLM_PROVIDER_ORDER", "QUICK_PROVIDER", "QUICK_MODEL")
for name in SECRET_NAMES:
    try:
        if name in st.secrets and not os.getenv(name):
            os.environ[name] = str(st.secrets[name])
    except Exception:                             # no secrets file (on a laptop): .env is used instead
        break

os.environ.setdefault("PATHAKAM_EMBEDDING_MODEL", "e5-small")
os.environ.setdefault("PATHAKAM_QDRANT_PATH", "/tmp/pathakam-qdrant")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
os.environ.setdefault("OMP_NUM_THREADS", "2")

from demo.texts import SCHEMES, TEXT                                  # noqa: E402
from src.api.logging_db import LogDB, cache_key                       # noqa: E402
from src.generate.answer import (                                     # noqa: E402
    MAX_QUESTION_CHARS, InvalidQuestion, mask_personal_info, validate_question)
from src.retrieve.text_utils import load_chunks                       # noqa: E402

AVATAR = str(ROOT / "demo" / "avatar.png")
USER_AVATAR = ":material/person:"
GITHUB_URL = "https://github.com/sreecharan1205/pathakam-ai"
DB_PATH = os.getenv("PATHAKAM_DB", "/tmp/pathakam.db")
HISTORY_MESSAGES = 6          # the last 3 exchanges are sent with a follow-up question

# Limits for a free, public demo (Groq's free tier allows a few hundred answers a day)
RATE_PER_MINUTE = int(os.getenv("RATE_PER_MINUTE", "5"))
RATE_PER_DAY = int(os.getenv("RATE_PER_DAY", "40"))
SERVER_PER_DAY = int(os.getenv("SERVER_PER_DAY", "300"))

st.set_page_config(page_title="Pathakam AI", page_icon=AVATAR, layout="centered",
                   initial_sidebar_state="collapsed")


# ---------- things loaded once and shared by every visitor ----------
class FakeAnswerer:
    """Used only for testing the screen (PATHAKAM_FAKE_ANSWERER=1): no models, no LLM."""

    def answer(self, question, language="auto", scheme=None, history=None):
        if "error" in question.lower():
            return {"request_id": uuid.uuid4().hex, "refused": True, "refusal_reason": "llm_unavailable",
                    "answer": "", "citations": [], "answer_language": "en"}
        follow_up = bool(history)
        return {
            "request_id": uuid.uuid4().hex, "query_type": "english", "answer_language": "en",
            "refused": False, "refusal_reason": None,
            "answer": ("Under PM-KISAN, a farmer family gets **Rs.6,000 a year** [1].\n"
                       "It is paid in three instalments:\n"
                       "- **Rs.2,000** every four months [1]\n"
                       "- straight into the bank account [2]\n"
                       "Would you like to check whether your family qualifies?"),
            "citations": [
                {"n": 1, "chunk_id": "c1", "doc_title": "PM-KISAN Operational Guidelines (revised)",
                 "page": 3, "published": "2019-02-24", "source_url": "https://pmkisan.gov.in"},
                {"n": 2, "chunk_id": "c2", "doc_title": "PM-KISAN FAQ", "page": 1,
                 "published": "", "source_url": ""}],
            "disclaimer": "Check the official source before you apply.",
            "standalone_question": "Who is eligible for PM-KISAN?" if follow_up else question,
            "topic_scheme": "PM-KISAN", "latency_ms": {"total": 900},
        }


@st.cache_resource(show_spinner=False)
def get_answerer():
    """Load the search models, the reranker and the LLM client (about a minute, once)."""
    if os.getenv("PATHAKAM_FAKE_ANSWERER") == "1":
        return FakeAnswerer()
    from qdrant_client import QdrantClient
    from src.retrieve import dense
    client = QdrantClient(path=str(dense.QDRANT_PATH))
    ready = client.collection_exists(dense.collection_name(dense.DEFAULT_MODEL))
    client.close()
    if not ready:                                  # after a restart: rebuild from the committed vectors
        dense.build_index(dense.DEFAULT_MODEL)
    from src.generate.answer import Answerer
    return Answerer()


@st.cache_resource(show_spinner=False)
def get_db() -> LogDB:
    return LogDB(DB_PATH)


@st.cache_resource(show_spinner=False)
def get_chunks() -> dict:
    if os.getenv("PATHAKAM_FAKE_ANSWERER") == "1":
        return {"c1": {"text": "Rs.6000 per year shall be released in three instalments of Rs.2000 each.",
                       "ocr": True}}
    return {c["chunk_id"]: c for c in load_chunks()}


class RateLimiter:
    """Questions per visitor (a hash of the address, kept only in memory) and for the whole app."""

    def __init__(self):
        self.recent = defaultdict(deque)
        self.daily = defaultdict(int)
        self.total = 0
        self.day = time.strftime("%Y-%m-%d")
        self.lock = threading.Lock()

    def check(self, user: str) -> str | None:
        with self.lock:
            today = time.strftime("%Y-%m-%d")
            if today != self.day:
                self.day, self.total = today, 0
                self.daily.clear()
            now = time.time()
            recent = self.recent[user]
            while recent and now - recent[0] > 60:
                recent.popleft()
            if self.total >= SERVER_PER_DAY:
                return "server_limit"
            if self.daily[user] >= RATE_PER_DAY:
                return "rate_limited_day"
            if len(recent) >= RATE_PER_MINUTE:
                return "rate_limited_minute"
            recent.append(now)
            self.daily[user] += 1
            self.total += 1
            return None


@st.cache_resource(show_spinner=False)
def get_shared():
    """The rate limiter and a lock so only one question is answered at a time (shared models)."""
    return {"limiter": RateLimiter(), "lock": threading.Lock()}


# ---------- the state of one visitor's chat ----------
def start_state() -> None:
    state = st.session_state
    if "ui" not in state:
        language = st.query_params.get("lang", "te")
        state.ui = language if language in TEXT else "te"
    state.setdefault("messages", [])          # {"role": "user"|"assistant", ...}
    state.setdefault("pending", None)         # a question sent by a button
    state.setdefault("conversation_id", uuid.uuid4().hex)
    state.setdefault("visitor", uuid.uuid4().hex[:16])


def visitor_id() -> str:
    """For rate limiting only: a hash of the visitor's address if Streamlit gives it, else this tab."""
    try:
        address = st.context.ip_address
    except Exception:
        address = None
    if isinstance(address, str) and address:
        return hashlib.sha256(address.encode()).hexdigest()[:16]
    return st.session_state.visitor


def send(question: str) -> None:
    """Button callback: ask this question on the next run."""
    st.session_state.pending = question


def new_chat() -> None:
    st.session_state.messages = []
    st.session_state.pending = None
    st.session_state.conversation_id = uuid.uuid4().hex


def set_language() -> None:
    choice = st.session_state.get("ui_choice") or st.session_state.ui
    st.session_state.ui = choice
    st.query_params["lang"] = choice           # a shared link opens in the same language


def pick_scheme() -> None:
    index = st.session_state.get("scheme_pick")
    if index is not None:
        scheme = SCHEMES[index]
        send(scheme[5] if st.session_state.ui == "te" else scheme[6])
    st.session_state.scheme_pick = None


def retry(position: int) -> None:
    """Remove the failed exchange and ask the same question again."""
    messages = st.session_state.messages
    question = messages[position - 1]["content"]
    del messages[position - 1:position + 1]
    send(question)


def save_feedback(request_id: str, key: str) -> None:
    value = st.session_state.get(key)
    if value is None:
        return
    try:
        db = get_db()
        if db.request_exists(request_id):
            db.save_feedback(request_id, "up" if value == 1 else "down", None)
            st.toast(TEXT[st.session_state.ui]["feedback_thanks"])
    except Exception:
        pass                                   # feedback must never break the chat


def conversation_so_far() -> list[dict]:
    """The finished earlier turns, so a follow-up like 'who is eligible?' is understood."""
    history, messages = [], st.session_state.messages
    for i, m in enumerate(messages):
        if m["role"] != "assistant" or not m.get("result"):
            continue
        if i > 0 and messages[i - 1]["role"] == "user":
            history.append({"role": "user", "content": messages[i - 1]["content"]})
        history.append({"role": "assistant", "content": m["result"]["answer"],
                        "language": m["result"].get("answer_language")})
    return history[-HISTORY_MESSAGES:]


# ---------- asking ----------
def ask(question: str) -> dict:
    """Return {"result": ...} or {"error": code}. Same rules as the /ask endpoint of the API."""
    try:
        question = validate_question(question)
    except InvalidQuestion:
        return {"error": "too_long"}
    shared = get_shared()
    refusal = shared["limiter"].check(visitor_id())
    if refusal:
        return {"error": refusal}

    db = get_db()
    masked = mask_personal_info(question)       # Aadhaar / phone numbers never reach the LLM or log
    history = conversation_so_far()
    key = cache_key(masked, "auto", None)
    start = time.time()
    if not history:                             # a first question asked before: no LLM tokens
        try:
            cached = db.get_cached(key)
        except Exception:
            cached = None
        if cached:
            result = {**cached, "request_id": uuid.uuid4().hex, "question_masked": masked,
                      "conversation_id": st.session_state.conversation_id,
                      "latency_ms": {"total": int((time.time() - start) * 1000)}}
            log(db, result, cache_hit=True)
            return {"result": result}

    with shared["lock"]:
        try:
            answerer = get_answerer()
            shared["loaded"] = True
            result = answerer.answer(masked, "auto", None, history=history)
        except Exception as exc:
            import traceback
            traceback.print_exc()
            log(db, {"request_id": uuid.uuid4().hex, "question_masked": masked,
                     "conversation_id": st.session_state.conversation_id, "refused": True,
                     "refusal_reason": "error", "error": f"{type(exc).__name__}: {exc}"})
            return {"error": "internal_error"}

    result["question_masked"] = masked
    result["conversation_id"] = st.session_state.conversation_id
    result["topic_scheme"] = (result.get("topic_scheme") or result.get("scheme_filter")
                              or (result.get("about_schemes") or [None])[0])
    log(db, result)
    if result.get("refusal_reason") == "llm_unavailable":
        return {"error": "llm_unavailable"}
    if not history:
        try:
            db.save_cached(key, result)
        except Exception:
            pass
    return {"result": result}


def log(db: LogDB, result: dict, cache_hit: bool = False) -> None:
    """Write to the log, but never let a logging problem cost the visitor their answer."""
    try:
        db.log_request(result, cache_hit=cache_hit)
    except Exception:
        pass


# ---------- showing an answer ----------
CITATION = re.compile(r"\s*\[(\d{1,2})\]")
LIST_LINE = re.compile(r"^(?:[-*•]\s+|\d{1,2}[.)]\s+)")


def to_markdown(answer: str, citations: list[dict]) -> str:
    """The answer as Markdown: citations become small kumkum dots ("bottu"), lists stay lists.
    The text is HTML-escaped first, so nothing in it can run as code in the page."""
    known = {c["n"] for c in citations}
    blocks, previous_was_list = [], False
    for raw in answer.split("\n"):
        line = raw.strip()
        if not line:
            continue
        line = html.escape(line, quote=False)
        line = line.replace("$", "\\$").replace("~", "\\~")      # no maths, no strike-through
        line = re.sub(r"^#", "\\#", line)
        line = re.sub(r"^[*•]\s+", "- ", line)
        line = CITATION.sub(lambda m: f' <span class="bottu">{m.group(1)}</span>'
                            if int(m.group(1)) in known else "", line)
        is_list = bool(LIST_LINE.match(line))
        if blocks and is_list and previous_was_list:
            blocks[-1] += "\n" + line
        else:
            blocks.append(line)
        previous_was_list = is_list
    return "\n\n".join(blocks)


def tidy_partial(text: str) -> str:
    """While the answer is being 'typed', hide a half-written marker at the cut-off end."""
    text = re.sub(r"\[\d{0,2}$", "", text)
    if text.count("**") % 2 == 1:
        text = text[::-1].replace("**", "", 1)[::-1]
    return text


def type_out(answer: str, citations: list[dict]) -> None:
    """Show the answer a few words at a time, the way chat assistants do (about a second)."""
    box = st.empty()
    words = re.split(r"(\s+)", answer)
    step = max(3, len(words) // 60)
    for end in range(step, len(words), step):
        box.markdown(to_markdown(tidy_partial("".join(words[:end])), citations), unsafe_allow_html=True)
        time.sleep(0.03)
    box.markdown(to_markdown(answer, citations), unsafe_allow_html=True)


MARKDOWN_SPECIAL = re.compile(r"([\\`*_{}\[\]()#+\-.!|>~$<])")


def plain(text: str) -> str:
    """Show text exactly as written (no Markdown, no HTML), keeping its line breaks."""
    return MARKDOWN_SPECIAL.sub(r"\\\1", text).replace("\n", "  \n")


def short(title: str, limit: int = 42) -> str:
    return title if len(title) <= limit else title[:limit - 1].rstrip() + "…"


def show_sources(result: dict, t: dict, key: str) -> None:
    citations = result.get("citations") or []
    if not citations:
        return
    chunks = get_chunks()
    st.caption(t["sources"])
    with st.container(horizontal=True, gap="small"):
        for c in citations:
            label = f"{c['n']}  {short(c['doc_title'])}, {t['page'].format(c['page'])}"
            with st.popover(label, key=f"src_{key}_{c['n']}"):
                st.markdown(f"**{html.escape(c['doc_title'])}**  \n{t['page'].format(c['page'])}")
                if c.get("published"):
                    st.caption(t["issued"].format(c["published"]))
                chunk = chunks.get(c["chunk_id"], {})
                if chunk.get("text"):
                    st.markdown(plain(chunk["text"]))
                if chunk.get("ocr"):
                    st.caption(t["scan_note"])
                if c.get("source_url"):
                    st.link_button(t["open_original"], c["source_url"])


def show_answer(message: dict, position: int, is_last: bool, t: dict) -> None:
    result = message["result"]
    question = st.session_state.messages[position - 1]["content"] if position else ""
    understood = result.get("standalone_question")
    if understood and understood.strip() != question.strip():
        st.caption(f"{t['understood_as']} {understood}")
    citations = result.get("citations") or []
    if message.get("fresh"):
        type_out(result["answer"], citations)
        message["fresh"] = False
    else:
        st.markdown(to_markdown(result["answer"], citations), unsafe_allow_html=True)
    show_sources(result, t, result["request_id"])

    key = f"fb_{result['request_id']}"
    st.feedback("thumbs", key=key, on_change=save_feedback, args=(result["request_id"], key))

    if is_last and not result.get("refused") and result.get("topic_scheme"):
        with st.container(horizontal=True, gap="small", key=f"followups_{position}"):
            for i, (label, text) in enumerate(t["follow_ups"]):
                st.button(label, key=f"fu_{position}_{i}", on_click=send, args=(text,))


def show_error(message: dict, position: int, is_last: bool, t: dict) -> None:
    code = message["error"]
    if code == "too_long":
        st.warning(t["too_long"].format(MAX_QUESTION_CHARS))
        return
    st.warning(t["errors"].get(code, t["errors"]["internal_error"]))
    if is_last and code in ("llm_unavailable", "internal_error"):
        st.button(t["retry"], key=f"retry_{position}", on_click=retry, args=(position,))


# ---------- the page ----------
def style() -> None:
    """The muggu-at-the-doorstep look of the React app, on top of Streamlit's theme."""
    st.markdown("""
<style>
.block-container { padding-top: 3.2rem; max-width: 46rem; }
.stMarkdown p, .stMarkdown li { line-height: 1.7; }
h1.wordmark {
  font-family: "Ponnala", "Mandali", serif; font-weight: 400; font-size: 2.4rem;
  line-height: 1.1; margin: 0; padding: 0; color: #2e3a2b;
}
p.wordmark-sub { color: #5d6754; margin: 0 0 .4rem; font-size: .95rem; }
[data-testid="stChatMessage"] {
  background: #fbfcf8; border: 1px solid #cfd6c8;
  border-radius: 6px 22px 22px 22px / 6px 20px 24px 20px; padding: .9rem 1rem;
}
/* the visitor's messages: turmeric (their avatar is an icon, Pathakam's is the muggu image) */
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarCustom"]) {
  background: #f6e4ad; border-color: #e1a40f;
  border-radius: 22px 6px 22px 22px / 20px 6px 24px 20px;
}
span.bottu {
  display: inline-flex; align-items: center; justify-content: center;
  min-width: 1.25rem; height: 1.25rem; padding: 0 .3rem; margin-left: .1rem;
  border-radius: 999px; background: #b8322a; color: #f3f1e8;
  font-size: .72rem; line-height: 1; vertical-align: .15em;
}
[data-testid="stPopover"] button p { font-size: .85rem; }
[data-testid="stCaptionContainer"] { color: #5d6754; }
[class*="st-key-followups"] button {
  border-radius: 999px; background: #f6e4ad; border-color: #e1a40f; min-height: 2.1rem;
}
[class*="st-key-followups"] button:hover { border-color: #b8322a; color: #23281f; }
p.footnote { color: #5d6754; font-size: .8rem; text-align: center; margin-top: .3rem; }
</style>""", unsafe_allow_html=True)


def header(t: dict) -> None:
    left, right = st.columns([3, 2], vertical_alignment="center")
    with left:
        st.markdown(f'<div class="lang-{st.session_state.ui}"><h1 class="wordmark">పథకం</h1>'
                    f'<p class="wordmark-sub">Pathakam AI</p></div>', unsafe_allow_html=True)
    with right:
        st.session_state.setdefault("ui_choice", st.session_state.ui)
        st.segmented_control(t["language"], ["te", "en"], key="ui_choice", on_change=set_language,
                             format_func=lambda code: "తెలుగు" if code == "te" else "English",
                             label_visibility="collapsed", width="stretch", required=True)


def sidebar(t: dict) -> None:
    with st.sidebar:
        st.button(t["new_chat"], on_click=new_chat, icon=":material/add:", width="stretch")
        st.subheader(t["schemes_title"])
        for level in ("central", "state"):
            st.caption(t["level"][level])
            for scheme in SCHEMES:
                if scheme[2] == level:
                    name = scheme[0] if st.session_state.ui == "te" else scheme[1]
                    line = scheme[3] if st.session_state.ui == "te" else scheme[4]
                    st.markdown(f"**{name}**  \n{line}")
        st.subheader(t["how_title"])
        for paragraph in t["how"]:
            st.markdown(paragraph)
        st.caption(t["made_by"])
        st.link_button(t["source_code"], GITHUB_URL, icon=":material/code:")


def welcome(t: dict) -> None:
    with st.chat_message("assistant", avatar=AVATAR):
        first, *rest = t["welcome"]
        st.markdown(f"**{first}**")
        for paragraph in rest:
            st.markdown(paragraph)
        if not st.session_state.messages:          # the buttons only while the chat is empty
            names = [(s[0] if st.session_state.ui == "te" else s[1]) for s in SCHEMES]
            st.pills(t["schemes_i_know"], list(range(len(SCHEMES))), key="scheme_pick",
                     format_func=lambda i: names[i], on_change=pick_scheme)
            st.caption(t["try_asking"])
            with st.container(horizontal=True, gap="small"):
                for i, example in enumerate(t["examples"]):
                    st.button(example, key=f"ex_{i}", on_click=send, args=(example,))


def warm_up(t: dict) -> None:
    """Load the models right after the first visitor's page is drawn, so the first answer is quick."""
    shared = get_shared()
    if not shared.get("loaded"):
        with st.spinner(t["loading"]):
            get_answerer()
            get_chunks()
        shared["loaded"] = True


def main() -> None:
    start_state()
    style()
    t = TEXT[st.session_state.ui]
    sidebar(t)
    header(t)
    welcome(t)

    messages = st.session_state.messages
    for position, message in enumerate(messages):
        is_last = position == len(messages) - 1
        if message["role"] == "user":
            with st.chat_message("user", avatar=USER_AVATAR):
                st.markdown(plain(message["content"]))
            continue
        with st.chat_message("assistant", avatar=AVATAR):
            if message.get("error"):
                show_error(message, position, is_last, t)
            else:
                show_answer(message, position, is_last, t)

    typed = st.chat_input(t["placeholder"], max_chars=MAX_QUESTION_CHARS)
    st.markdown(f'<p class="footnote">{t["footnote"]}</p>', unsafe_allow_html=True)
    question = typed or st.session_state.pending
    st.session_state.pending = None
    if not question or not question.strip():
        warm_up(t)
        return

    question = question.strip()
    with st.chat_message("user", avatar=USER_AVATAR):
        st.markdown(plain(question))
    with st.chat_message("assistant", avatar=AVATAR):
        loading = not get_shared().get("loaded")
        with st.spinner(t["loading"] if loading else t["thinking"]):
            reply = ask(question)
    messages.append({"role": "user", "content": question})
    if "error" in reply:
        messages.append({"role": "assistant", "error": reply["error"]})
    else:
        messages.append({"role": "assistant", "result": reply["result"], "fresh": True})
    st.rerun()


main()
