"""
bm25.py - keyword search over the chunks with BM25.

HOW TO TRY IT (from the project folder, with (.venv) active):
    python -m src.retrieve.bm25 "What documents are needed for Aasara pension?"
    python -m src.retrieve.bm25 "రైతు భరోసా ఎకరానికి ఎంత"
    python -m src.retrieve.bm25 --scheme "PM-KISAN" "eKYC"

HOW IT WORKS:
    BM25 scores a chunk higher when it contains the query's words, especially words that
    are rare in the whole collection (like "Aasara" or "eKYC"), and it stops rewarding a
    word after it appears a few times. The text searched for each chunk is its document
    title + section + text, so a Telugu chunk can still match the scheme's English name.

USED BY: hybrid.py (combines BM25 with vector search) and the evaluation scripts.

Requirements covered: RET-1 (BM25 keyword retrieval), QRY-5 (optional scheme filter).
"""
import argparse

from rank_bm25 import BM25Okapi

from src.retrieve.text_utils import load_chunks, tokenize

ALL_SCHEMES = "Multiple"   # chunks tagged "Multiple" (budget speeches) pass every scheme filter


class BM25Search:
    """Build a BM25 index over the chunks once, then answer many queries quickly."""

    def __init__(self, chunks: list[dict]):
        self.chunks = chunks
        corpus = [tokenize(f"{c['title']} {c['section']} {c['text']}") for c in chunks]
        self.index = BM25Okapi(corpus)

    def search(self, query: str, k: int = 20, scheme: str | None = None) -> list[tuple[dict, float]]:
        """Return the top-k (chunk, score) pairs; optionally only one scheme (+ 'Multiple')."""
        scores = self.index.get_scores(tokenize(query))
        ranked = sorted(range(len(self.chunks)), key=lambda i: scores[i], reverse=True)
        results = []
        for i in ranked:
            chunk = self.chunks[i]
            if scheme and chunk["scheme"] not in (scheme, ALL_SCHEMES):
                continue
            if scores[i] <= 0:
                break                       # no query word in this or any lower chunk
            results.append((chunk, float(scores[i])))
            if len(results) == k:
                break
        return results


def print_results(results: list[tuple[dict, float]]) -> None:
    for rank, (chunk, score) in enumerate(results, start=1):
        snippet = " ".join(chunk["text"].split())[:150]
        print(f"{rank}. [{score:.2f}] {chunk['chunk_id']}  ({chunk['scheme']}, page {chunk['page']})")
        print(f"   {snippet}...")


def main() -> None:
    parser = argparse.ArgumentParser(description="BM25 keyword search over the chunks.")
    parser.add_argument("query", help="the question to search for")
    parser.add_argument("-k", type=int, default=5, help="how many results to show")
    parser.add_argument("--scheme", default=None, help="only search one scheme, e.g. PM-KISAN")
    args = parser.parse_args()

    search = BM25Search(load_chunks())
    print_results(search.search(args.query, k=args.k, scheme=args.scheme))


if __name__ == "__main__":
    main()