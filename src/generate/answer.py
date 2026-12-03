"""
answer.py - the full online pipeline: question in -> cited answer (or a refusal) out.

HOW TO TRY IT (from the project folder, with (.venv) active; needs the dense index and .env):
    python -m src.generate.answer "PM-KISAN lo enta dabbu vastundi?"
    python -m src.generate.answer "Which IPL team will win?"                  # should refuse
    python -m src.generate.answer --language en "వృద్ధాప్య పింఛను ఎంత?"        # force English answer
    python -m src.generate.answer --scheme "Cheyutha Pension" "pension amount for widows"

THE STEPS (section 6.2 of the requirements):
    1. Check the input: not empty, at most 500 characters                         (QRY-3)
    2. Mask phone numbers and Aadhaar-like numbers before anything else sees them (QRY-4)
    3. Understand the query: type + Telugu-script version of romanized Telugu     (QRY-1/2)
       + an extra query with scheme names / key words in both languages, and an automatic
       scheme filter when exactly one scheme is named (schemes.py)               (QRY-5)
    4. Retrieve: BM25 + dense, merged with RRF (top 20)                            (RET-1..3)
    5. Rerank with the cross-encoder (the question and, for romanized Telugu, its Telugu-script
       version; best score wins), drop near-duplicates, keep the top 5 with at most 2 from
       any one document                                                            (RET-4/5)
    6. Evidence check: if the best reranker score is below the threshold, REFUSE
       without calling the LLM. Questions about a scheme we cover always go on to the LLM,
       because the reranker's scores for Telugu questions are too low to trust     (SAF-1)
    7. Generate the answer with the LLM using the strict prompt                     (GEN-1..6)
    8. Verify: keep only sentences with valid citations and supported numbers;
       refuse if nothing grounded is left                                          (SAF-2)
    9. Return answer + citations + disclaimer + timings + token usage              (SAF-4, LOG-1)

REFUSAL_THRESHOLD is a starting value; experiment E5 tunes it on the dev questions.
"""
import argparse
import re
import time
import uuid

from src.generate.citations import check_answer
from src.generate.llm import LLMClient, LLMUnavailable
from src.generate.prompts import DISCLAIMER, NO_ANSWER, build_messages, refusal_text
from src.generate.conversation import carry_language, rewrite_question, tidy_history
from src.retrieve.schemes import auto_scheme_filter, detect_topic_schemes, expansion_variant
from src.retrieve.text_utils import tokenize
from src.retrieve.transliterate import answer_language, query_variants

MAX_QUESTION_CHARS = 500
RETRIEVE_K = 20              # hybrid candidates passed to the reranker
TOP_N = 5                    # passages given to the LLM
REFUSAL_THRESHOLD = 0.30     # best reranker score needed to attempt an answer (tuned in E5)
# For a question about a scheme we cover, the reranker score is not trusted for refusing: the
# multilingual MiniLM gave the RIGHT passage only 0.03-0.18 for Telugu, romanized and long
# "I am a 60 year old widow..." questions (stress test, 1 Dec 2026: 7 wrong refusals).
# Those questions always go to the LLM, which replies NO_ANSWER when the passages do not help
# (it did so correctly for all 4 unsupported questions in the same test).
SCHEME_QUESTION_THRESHOLD = 0.0
DUPLICATE_OVERLAP = 0.7      # word overlap above which two passages count as near-duplicates
MAX_PER_DOCUMENT = 2         # at most this many of the TOP_N passages from one document
# For a question about one scheme, the best passage of each of that scheme's OWN documents
# (its government orders and guidelines) is always included, up to this many documents.
# Stress test run 3: 280 of the 402 chunks are budget speeches, which pass every scheme filter.
# When the reranker could not read a scanned GO ("AaSara pensions 4re meant ..." scored 0.01),
# budget speech pages took all 5 slots and the 2019 GO with the current pension rules was lost.
SCHEME_DOCUMENT_SLOTS = 3

PHONE = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")
AADHAAR = re.compile(r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)")


class InvalidQuestion(ValueError):
    """The question is empty or too long (shown to the user as a friendly message)."""


def mask_personal_info(text: str) -> str:
    """QRY-4: replace phone numbers and 12-digit Aadhaar-like numbers before logging/LLM."""
    text = AADHAAR.sub("[AADHAAR]", text)
    return PHONE.sub("[PHONE]", text)


def validate_question(question: str) -> str:
    question = (question or "").strip()
    if not question:
        raise InvalidQuestion("Please type a question.")
    if len(question) > MAX_QUESTION_CHARS:
        raise InvalidQuestion(f"Please keep the question under {MAX_QUESTION_CHARS} characters.")
    return question


def drop_near_duplicates(scored: list[tuple[dict, float]]) -> list[tuple[dict, float]]:
    """RET-5: skip a passage whose words overlap heavily with a better-scored one.
    If the later one is LONGER (it contains the short one), keep the longer text at the better
    score - otherwise a short tail chunk could push out the full chunk that holds the answer."""
    kept, kept_words = [], []
    for chunk, score in scored:
        words = set(tokenize(chunk["text"]))
        duplicate_of = next(
            (i for i, other in enumerate(kept_words)
             if len(words & other) / max(1, min(len(words), len(other))) > DUPLICATE_OVERLAP),
            None,
        )
        if duplicate_of is None:
            kept.append((chunk, score))
            kept_words.append(words)
        elif len(words) > len(kept_words[duplicate_of]):
            kept[duplicate_of] = (chunk, kept[duplicate_of][1])
            kept_words[duplicate_of] = words
    return kept


def rerank_with_variants(reranker, queries: list[str],
                         candidates: list[tuple[dict, float]]) -> list[tuple[dict, float]]:
    """Score every candidate with each query and keep its best score.
    Used with the question and its Telugu-script version (for romanized questions), which are
    both natural sentences. NOT with the keyword list from schemes.py: in stress test run 2 that
    list ("Aasara pension ఆసరా old age ...") gave almost every pension chunk a score above 0.9,
    and the many 2014 guideline pages pushed the 2019 GO with the current amounts out of the top 5."""
    best: dict[str, tuple[dict, float]] = {}
    for query in dict.fromkeys(queries):                     # each different query once
        for chunk, score in reranker.rerank(query, candidates, top_n=len(candidates)):
            if chunk["chunk_id"] not in best or score > best[chunk["chunk_id"]][1]:
                best[chunk["chunk_id"]] = (chunk, score)
    return sorted(best.values(), key=lambda pair: pair[1], reverse=True)


def limit_per_document(scored: list[tuple[dict, float]], top_n: int = TOP_N,
                       per_document: int = MAX_PER_DOCUMENT) -> list[tuple[dict, float]]:
    """Pick the top_n passages with at most per_document from any one document, so one long
    document cannot fill all the slots (run 2: five pages of the 2014 Aasara guidelines hid the
    2019 GO; five PM-JAY pages hid Aarogyasri in a comparison question). If there are not
    enough other documents, the remaining slots are filled in score order."""
    chosen, per_doc, skipped = [], {}, []
    for chunk, score in scored:
        doc = chunk.get("doc_id", chunk["chunk_id"])
        if per_doc.get(doc, 0) < per_document:
            chosen.append((chunk, score))
            per_doc[doc] = per_doc.get(doc, 0) + 1
        else:
            skipped.append((chunk, score))
        if len(chosen) == top_n:
            return chosen
    chosen += skipped[: top_n - len(chosen)]
    return sorted(chosen, key=lambda pair: pair[1], reverse=True)


def select_passages(scored: list[tuple[dict, float]], scheme: str | None = None,
                    top_n: int = TOP_N, per_document: int = MAX_PER_DOCUMENT,
                    scheme_slots: int = SCHEME_DOCUMENT_SLOTS) -> list[tuple[dict, float]]:
    """Choose the TOP_N passages for the LLM from the reranked candidates.
    With a scheme: first the best passage from each of the scheme's own documents (at most
    scheme_slots documents, in score order), then the best of the rest (budget speeches
    included), never more than per_document from one document. The scheme's own passages
    come first in the list, because they are the official source for its rules and amounts.
    Without a scheme, or if none of its documents was found: the old rule (limit_per_document)."""
    own = [pair for pair in scored if scheme and pair[0].get("scheme") == scheme]
    if not own:
        return limit_per_document(scored, top_n, per_document)
    first, seen_docs = [], set()
    for chunk, score in own:
        doc = chunk.get("doc_id", chunk["chunk_id"])
        if doc not in seen_docs:
            first.append((chunk, score))
            seen_docs.add(doc)
        if len(first) == min(scheme_slots, top_n):
            break
    counts = {doc: 1 for doc in seen_docs}
    taken = {chunk["chunk_id"] for chunk, _ in first}
    rest, skipped = [], []
    for chunk, score in scored:
        if len(first) + len(rest) == top_n:
            break
        if chunk["chunk_id"] in taken:
            continue
        doc = chunk.get("doc_id", chunk["chunk_id"])
        if counts.get(doc, 0) < per_document:
            rest.append((chunk, score))
            counts[doc] = counts.get(doc, 0) + 1
        else:
            skipped.append((chunk, score))
    rest += skipped[: top_n - len(first) - len(rest)]
    return first + sorted(rest, key=lambda pair: pair[1], reverse=True)


class Answerer:
    """Loads search, reranker and LLM once; answers many questions."""

    def __init__(self, search=None, reranker=None, llm=None):
        if search is None:
            from src.retrieve.hybrid import HybridSearch
            search = HybridSearch()
        if reranker is None:
            from src.retrieve.rerank import Reranker
            reranker = Reranker()
        self.search = search
        self.reranker = reranker
        self.llm = llm or LLMClient()

    def retrieve(self, question: str, language: str = "auto", scheme: str | None = None,
                 history: list[dict] | None = None) -> dict:
        """Steps 1-5: understand the question, search, rerank and choose the passages.
        Uses no LLM tokens unless there is a conversation (then the follow-up is rewritten).
        Also used on its own by scripts/retrieval_check.py."""
        timings = {}
        start = time.time()
        question = mask_personal_info(validate_question(question))
        history = tidy_history(history)
        # a follow-up ("evaru arhulu?") becomes a standalone question for search and the scheme
        standalone, rewrite_method, rewrite_tokens = rewrite_question(self.llm, history, question)
        query_type, variants = query_variants(question)
        if standalone != question:
            variants = [standalone] + variants + query_variants(standalone)[1][1:]
        extra = expansion_variant(standalone if standalone != question else question)
        if extra:
            variants.append(extra)                   # "Aasara pension ఆసరా old age వృద్ధాప్య ..."
        search_scheme = scheme or auto_scheme_filter(standalone)
        about_schemes = [scheme] if scheme else detect_topic_schemes(standalone)
        threshold = SCHEME_QUESTION_THRESHOLD if about_schemes else REFUSAL_THRESHOLD
        if language == "auto":
            lang = carry_language(question, answer_language(query_type, question), history)
        else:
            lang = language
        timings["understand"] = time.time() - start

        t = time.time()
        candidates = self.search.search(variants, k=RETRIEVE_K, scheme=search_scheme)
        timings["retrieve"] = time.time() - t

        t = time.time()
        if standalone != question:
            rerank_queries = [standalone]            # a bare follow-up ("evaru arhulu?") scores poorly
        else:
            rerank_queries = [question] + [v for v in variants if v != extra]   # not the keyword list
        reranked = rerank_with_variants(self.reranker, rerank_queries, candidates)
        reranked = drop_near_duplicates(reranked)
        passages_scored = select_passages(reranked, search_scheme)
        timings["rerank"] = time.time() - t
        return {"question": question, "history": history, "standalone": standalone,
                "rewrite_method": rewrite_method, "rewrite_tokens": rewrite_tokens,
                "query_type": query_type, "variants": variants, "search_scheme": search_scheme,
                "about_schemes": about_schemes, "threshold": threshold, "lang": lang,
                "passages_scored": passages_scored, "reranked": reranked,
                "timings": timings, "start": start}

    def answer(self, question: str, language: str = "auto", scheme: str | None = None,
               history: list[dict] | None = None) -> dict:
        """Answer one question. history = the earlier turns of the conversation, oldest first:
        [{"role": "user" | "assistant", "content": ..., "language": ...}] (see conversation.py)."""
        found = self.retrieve(question, language, scheme, history)
        question, history, standalone = found["question"], found["history"], found["standalone"]
        lang, search_scheme, threshold = found["lang"], found["search_scheme"], found["threshold"]
        passages_scored, timings, start = found["passages_scored"], found["timings"], found["start"]
        top_score = max((score for _, score in passages_scored), default=0.0)

        result = {
            "request_id": uuid.uuid4().hex,
            "question_masked": question,
            "query_type": found["query_type"],
            "answer_language": lang,
            "query_variants": found["variants"],
            "standalone_question": standalone,
            "rewrite_method": found["rewrite_method"],   # none | llm | fallback
            "rewrite_tokens": found["rewrite_tokens"],
            "history_turns": len(history),
            "scheme_filter": search_scheme,
            "about_schemes": found["about_schemes"],
            "refusal_threshold": threshold,
            "retrieved": [{"chunk_id": c["chunk_id"], "score": round(s, 4)} for c, s in passages_scored],
            "top_score": round(top_score, 4),
            "refused": False,
            "refusal_reason": None,
            "answer": "",
            "citations": [],
            "disclaimer": DISCLAIMER[lang],
            "provider": None,
            "model": None,
            "tokens": {"input": 0, "output": 0},
            "removed_sentences": [],
            "repaired_citations": [],
            "raw_answer": "",                        # the LLM's text before the citation check
        }
        main_scheme = passages_scored[0][0].get("scheme") if passages_scored else search_scheme

        def refuse(reason: str) -> dict:
            result.update(refused=True, refusal_reason=reason,
                          answer=refusal_text(lang, search_scheme or main_scheme), citations=[])
            timings["total"] = time.time() - start
            result["latency_ms"] = {k: int(v * 1000) for k, v in timings.items()}
            return result

        # 6. evidence check BEFORE calling the LLM (SAF-1)
        if not passages_scored or top_score < threshold:
            return refuse("low_retrieval_score")

        # 7. generate
        passages = [chunk for chunk, _ in passages_scored]
        t = time.time()
        try:
            reply = self.llm.generate(build_messages(question, passages, lang, history, standalone))
        except LLMUnavailable as error:
            timings["generate"] = time.time() - t
            result["error"] = str(error)             # e.g. "groq: ... tokens per day (TPD)"
            return refuse("llm_unavailable")
        timings["generate"] = time.time() - t
        result.update(provider=reply.provider, model=reply.model, raw_answer=reply.text,
                      tokens={"input": reply.input_tokens, "output": reply.output_tokens})
        if NO_ANSWER in reply.text:
            return refuse("llm_no_answer")

        # 8. verify citations (SAF-2)
        t = time.time()
        # what the user said earlier counts as "from the user" too ("I am 62" -> "you are 62")
        said_by_user = " ".join([h["content"] for h in history if h["role"] == "user"] + [question])
        checked = check_answer(reply.text, passages, said_by_user)
        timings["verify"] = time.time() - t
        result["removed_sentences"] = checked.removed
        result["repaired_citations"] = checked.repaired
        if not checked.text:
            return refuse("no_grounded_sentences")

        result["answer"] = checked.text
        result["citations"] = [
            {
                "n": n,
                "chunk_id": passages[n - 1]["chunk_id"],
                "doc_title": passages[n - 1]["title"],
                "page": passages[n - 1]["page"],
                "published": passages[n - 1]["published"],
                "source_url": passages[n - 1]["source_url"],
            }
            for n in checked.cited
        ]
        timings["total"] = time.time() - start
        result["latency_ms"] = {k: int(v * 1000) for k, v in timings.items()}
        return result


def print_result(result: dict) -> None:
    print(f"query type: {result['query_type']}   answer language: {result['answer_language']}"
          f"   scheme filter: {result['scheme_filter']}")
    print(f"top reranker score: {result['top_score']}   refused: {result['refused']}"
          + (f" ({result['refusal_reason']})" if result["refused"] else ""))
    print("\n" + result["answer"] + "\n")
    for c in result["citations"]:
        print(f"  [{c['n']}] {c['doc_title']}, page {c['page']} ({c['published'] or 'no date'})")
        print(f"      {c['source_url']}")
    print(f"\n{result['disclaimer']}")
    if result["removed_sentences"]:
        print("\nRemoved by citation check:")
        for r in result["removed_sentences"]:
            print(f"  - {r}")
    if result.get("repaired_citations"):
        print("\nCitations added by the check:")
        for r in result["repaired_citations"]:
            print(f"  - {r}")
    print(f"\ntimings (ms): {result['latency_ms']}")
    if result["provider"]:
        print(f"LLM: {result['provider']} / {result['model']}, tokens {result['tokens']}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Answer a question with citations (or refuse).")
    parser.add_argument("question")
    parser.add_argument("--language", default="auto", choices=["auto", "te", "en"])
    parser.add_argument("--scheme", default=None)
    args = parser.parse_args()
    try:
        answerer = Answerer()
        print_result(answerer.answer(args.question, args.language, args.scheme))
        answerer.search.close()
    except InvalidQuestion as error:
        print(f"Invalid question: {error}")


if __name__ == "__main__":
    main()
