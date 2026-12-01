"""
hybrid.py - combine keyword search (BM25) and vector search (dense) with Reciprocal Rank Fusion.

HOW TO TRY IT (from the project folder, with (.venv) active; needs the dense index built):
    python -m src.retrieve.hybrid "ఈకేవైసీ ఎలా చేయాలి"
    python -m src.retrieve.hybrid --scheme "Cheyutha Pension" "old age pension amount"

WHY HYBRID:
    BM25 is good at exact words (scheme names, GO numbers, amounts like "2016").
    Dense search is good at meaning across languages/scripts ("ఈకేవైసీ" finds "e-KYC").
    Each misses things the other finds, so we merge their result lists.

HOW RECIPROCAL RANK FUSION (RRF) WORKS:
    Every result list gives each chunk a score of 1 / (RRF_K + rank), where rank 1 is the top.
    A chunk's final score is the sum over all lists it appears in. RRF uses only positions,
    not raw scores, so BM25 scores (like 25.9) and cosine scores (like 0.56) never need to be
    put on the same scale. RRF_K = 60 is the standard value from the original RRF paper.

    You can pass several versions of the same question (e.g. the original romanized Telugu
    AND its Telugu-script transliteration); each version adds its own BM25 and dense lists.

USED BY: the answering pipeline (rerank -> generate) and the evaluation scripts.

Requirements covered: RET-3 (merge BM25 and dense with RRF), QRY-2 (search with several
forms of the query), QRY-5 (scheme filter). BM25 and dense run in parallel threads.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor

from src.retrieve.bm25 import BM25Search, print_results
from src.retrieve.dense import DEFAULT_MODEL, MODELS, DenseSearch
from src.retrieve.text_utils import load_chunks

RRF_K = 60            # standard RRF constant
CANDIDATES = 50       # how many results each retriever contributes before fusion


def reciprocal_rank_fusion(ranked_lists: list[list[dict]]) -> list[tuple[dict, float]]:
    """Merge several ranked lists of chunks into one list of (chunk, RRF score), best first."""
    scores: dict[str, float] = {}
    chunk_by_id: dict[str, dict] = {}
    for ranked in ranked_lists:
        for rank, chunk in enumerate(ranked, start=1):
            cid = chunk["chunk_id"]
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (RRF_K + rank)
            chunk_by_id[cid] = chunk
    best = sorted(scores, key=scores.get, reverse=True)
    return [(chunk_by_id[cid], scores[cid]) for cid in best]


class HybridSearch:
    """Holds one BM25 index and one dense index; answers queries with RRF over both."""

    def __init__(self, model_key: str = DEFAULT_MODEL, dense: DenseSearch | None = None):
        self.bm25 = BM25Search(load_chunks())
        self.dense = dense or DenseSearch(model_key)

    def search(self, queries: str | list[str], k: int = 20, scheme: str | None = None,
               candidates: int = CANDIDATES) -> list[tuple[dict, float]]:
        """Run BM25 and dense for every query version in parallel, then fuse with RRF."""
        if isinstance(queries, str):
            queries = [queries]
        with ThreadPoolExecutor(max_workers=2) as pool:
            bm25_job = pool.submit(lambda: [self.bm25.search(q, candidates, scheme) for q in queries])
            dense_job = pool.submit(lambda: [self.dense.search(q, candidates, scheme) for q in queries])
            result_lists = bm25_job.result() + dense_job.result()
        ranked_lists = [[chunk for chunk, _ in results] for results in result_lists]
        return reciprocal_rank_fusion(ranked_lists)[:k]

    def close(self) -> None:
        self.dense.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Hybrid (BM25 + dense, RRF) search over the chunks.")
    parser.add_argument("query", nargs="+", help="one or more versions of the question")
    parser.add_argument("--model", default=DEFAULT_MODEL, choices=MODELS, help="embedding model")
    parser.add_argument("-k", type=int, default=5, help="how many results to show")
    parser.add_argument("--scheme", default=None, help="only search one scheme, e.g. PM-KISAN")
    args = parser.parse_args()

    search = HybridSearch(args.model)
    print_results(search.search(args.query, k=args.k, scheme=args.scheme))
    search.close()


if __name__ == "__main__":
    main()