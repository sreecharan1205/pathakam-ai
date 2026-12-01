"""
rerank.py - re-score the top hybrid results with a cross-encoder and keep the best few.

HOW TO TRY IT (from the project folder, with (.venv) active; needs the dense index built):
    python -m src.retrieve.rerank "ఈకేవైసీ ఎలా చేయాలి"
    python -m src.retrieve.rerank --reranker minilm "old age pension amount"     # lighter model
    python -m src.retrieve.rerank --no-rerank "old age pension amount"           # hybrid only (E3)

WHY RERANK:
    BM25 and dense search look at the question and each chunk SEPARATELY, so they are fast
    but rough. A cross-encoder reads the question and one chunk TOGETHER and judges how well
    that chunk answers it. That is far more accurate, but too slow to run on all 422 chunks,
    so it only re-scores the top 20 hybrid results and we keep the top 5.

    The reranker's score is between 0 and 1. The best score is later used to decide whether
    there is enough evidence to answer at all (refusal threshold, SAF-1).

MODELS (compare them in experiment E3):
    "bge"    BAAI/bge-reranker-v2-m3 (~2.3 GB, multilingual, most accurate, slower on CPU)
    "minilm" cross-encoder/mmarco-mMiniLMv2-L12-H384-v1 (~0.5 GB, multilingual, much faster)
    The first run downloads the model; later runs reuse it.

Requirement covered: RET-4 (rerank the top 20 with a multilingual cross-encoder, keep 3-5).
"""
import argparse
import math
import time

from src.retrieve.bm25 import print_results
from src.retrieve.dense import DEFAULT_MODEL
from src.retrieve.hybrid import HybridSearch

RERANKERS = {
    "bge": "BAAI/bge-reranker-v2-m3",
    "minilm": "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1",
}
DEFAULT_RERANKER = "minilm" 
RERANK_CANDIDATES = 20   # how many hybrid results the cross-encoder reads
TOP_N = 5                # how many chunks are kept for answering
MAX_TOKENS = 256         # question + chunk are cut to this length (keeps CPU time down)


def to_probability(score: float) -> float:
    """Map a raw model score (logit) to 0..1; scores already in 0..1 stay as they are."""
    return score if 0.0 <= score <= 1.0 else 1.0 / (1.0 + math.exp(-score))


class Reranker:
    def __init__(self, key: str = DEFAULT_RERANKER, model=None):
        if model is None:
            from sentence_transformers import CrossEncoder   # imported here: slow to load
            model = CrossEncoder(RERANKERS[key], max_length=MAX_TOKENS)
        self.model = model

    def rerank(self, query: str, candidates: list[tuple[dict, float]],
               top_n: int = TOP_N) -> list[tuple[dict, float]]:
        """Return the top_n (chunk, reranker score 0..1) pairs, best first."""
        if not candidates:
            return []
        pairs = [(query, f"{chunk['title']}\n{chunk['text']}") for chunk, _ in candidates]
        raw_scores = self.model.predict(pairs, batch_size=len(pairs), show_progress_bar=False)
        scored = [(chunk, to_probability(float(s))) for (chunk, _), s in zip(candidates, raw_scores)]
        scored.sort(key=lambda pair: pair[1], reverse=True)
        return scored[:top_n]


def main() -> None:
    parser = argparse.ArgumentParser(description="Hybrid search + cross-encoder reranking.")
    parser.add_argument("query", help="the question")
    parser.add_argument("--reranker", default=DEFAULT_RERANKER, choices=RERANKERS)
    parser.add_argument("--no-rerank", action="store_true", help="show hybrid results only")
    parser.add_argument("--scheme", default=None, help="only search one scheme, e.g. PM-KISAN")
    args = parser.parse_args()

    search = HybridSearch(DEFAULT_MODEL)
    reranker = None if args.no_rerank else Reranker(args.reranker)

    start = time.time()
    candidates = search.search(args.query, k=RERANK_CANDIDATES, scheme=args.scheme)
    retrieve_ms = (time.time() - start) * 1000
    if reranker:
        start = time.time()
        results = reranker.rerank(args.query, candidates)
        rerank_ms = (time.time() - start) * 1000
        print(f"retrieve {retrieve_ms:.0f} ms, rerank {rerank_ms:.0f} ms\n")
    else:
        results = candidates[:TOP_N]
        print(f"retrieve {retrieve_ms:.0f} ms (no reranking)\n")
    print_results(results)
    search.close()


if __name__ == "__main__":
    main()