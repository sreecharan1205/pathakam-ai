"""
dense.py - vector ("dense") search: find chunks with similar MEANING, even with no shared words.

HOW TO RUN (from the project folder, with (.venv) active):
    1) Build the vector index once (and again whenever chunks change):
         python -m src.retrieve.dense --build                     # default model: bge-m3
         python -m src.retrieve.dense --build --model e5-base     # second model, for experiment E2
    2) Search:
         python -m src.retrieve.dense "ఈకేవైసీ ఎలా చేయాలి"
         python -m src.retrieve.dense --model e5-base --scheme PM-KISAN "how to do eKYC"

HOW IT WORKS:
    An embedding model turns every chunk into a list of numbers (a vector) that captures its
    meaning. Telugu and English texts about the same thing get similar vectors, because the
    models below are multilingual. A question is turned into a vector the same way, and
    Qdrant returns the chunks whose vectors are closest (cosine similarity).

    The first run downloads the model from Hugging Face (bge-m3 is ~2.3 GB, e5-base ~1.1 GB)
    into your user cache folder; later runs reuse it. On a laptop CPU, building the index
    for ~420 chunks takes a few minutes.

STORAGE: Qdrant in "local mode" - a folder on disk (data/index/qdrant), no server needed.
    Each model gets its own collection ("chunks_bge-m3", "chunks_e5-base"), so both can be
    compared. Only one program at a time can open this folder.

Requirement covered: RET-2 (dense retrieval with a multilingual model; compare two models),
QRY-5 (optional scheme filter).
"""
import argparse
import time
from pathlib import Path

from qdrant_client import QdrantClient, models

from src.retrieve.text_utils import load_chunks

QDRANT_PATH = Path("data/index/qdrant")
ALL_SCHEMES = "Multiple"   # chunks tagged "Multiple" (budget speeches) pass every scheme filter

# The embedding models we compare (experiment E2). e5 models expect "query: " / "passage: "
# in front of the text; bge-m3 does not need anything.
MODELS = {
    "bge-m3": {"name": "BAAI/bge-m3", "query_prefix": "", "doc_prefix": ""},
    "e5-base": {"name": "intfloat/multilingual-e5-base", "query_prefix": "query: ", "doc_prefix": "passage: "},
    "e5-small": {"name": "intfloat/multilingual-e5-small", "query_prefix": "query: ", "doc_prefix": "passage: "},
}
DEFAULT_MODEL = "bge-m3"
MAX_TOKENS = 1024        # longest input read (bge-m3); e5 models are capped at their own 512
BATCH_SIZE = 8           # chunks embedded at once; lower it if your laptop runs out of memory


def collection_name(model_key: str) -> str:
    return f"chunks_{model_key}"


def load_model(model_key: str):
    """Load the sentence-transformers model (downloads it the first time)."""
    from sentence_transformers import SentenceTransformer   # imported here: it is slow to load

    model = SentenceTransformer(MODELS[model_key]["name"])
    model.max_seq_length = min(MAX_TOKENS, model.max_seq_length)  # e5 models stop at 512
    return model


def chunk_to_text(chunk: dict) -> str:
    """The text that represents a chunk: title and section give context to short chunks."""
    return f"{chunk['title']}\n{chunk['section']}\n{chunk['text']}"


def build_index(model_key: str, model=None) -> None:
    """Embed every chunk and (re)create this model's Qdrant collection."""
    chunks = load_chunks()
    model = model or load_model(model_key)
    prefix = MODELS[model_key]["doc_prefix"]

    print(f"Embedding {len(chunks)} chunks with {MODELS[model_key]['name']} ...")
    start = time.time()
    vectors = model.encode(
        [prefix + chunk_to_text(c) for c in chunks],
        batch_size=BATCH_SIZE,
        show_progress_bar=True,
        normalize_embeddings=True,
    )
    print(f"Embedded in {time.time() - start:.0f} s, vector size {len(vectors[0])}")

    QDRANT_PATH.mkdir(parents=True, exist_ok=True)
    client = QdrantClient(path=str(QDRANT_PATH))
    name = collection_name(model_key)
    if client.collection_exists(name):
        client.delete_collection(name)
    client.create_collection(
        collection_name=name,
        vectors_config=models.VectorParams(size=len(vectors[0]), distance=models.Distance.COSINE),
    )
    client.upsert(
        collection_name=name,
        points=[
            models.PointStruct(id=i, vector=vector.tolist(), payload=chunk)
            for i, (chunk, vector) in enumerate(zip(chunks, vectors))
        ],
    )
    print(f"Saved {len(chunks)} vectors to collection '{name}' in {QDRANT_PATH}/")
    client.close()


class DenseSearch:
    """Load the model and the Qdrant collection once, then answer many queries."""

    def __init__(self, model_key: str = DEFAULT_MODEL, model=None):
        self.model_key = model_key
        self.model = model or load_model(model_key)
        self.client = QdrantClient(path=str(QDRANT_PATH))
        if not self.client.collection_exists(collection_name(model_key)):
            raise SystemExit(f"No index for {model_key}. Run: python -m src.retrieve.dense --build --model {model_key}")

    def search(self, query: str, k: int = 20, scheme: str | None = None) -> list[tuple[dict, float]]:
        """Return the top-k (chunk, cosine similarity) pairs; optionally one scheme (+ 'Multiple')."""
        prefix = MODELS[self.model_key]["query_prefix"]
        vector = self.model.encode(prefix + query, normalize_embeddings=True)
        query_filter = None
        if scheme:
            query_filter = models.Filter(must=[
                models.FieldCondition(key="scheme", match=models.MatchAny(any=[scheme, ALL_SCHEMES]))
            ])
        hits = self.client.query_points(
            collection_name=collection_name(self.model_key),
            query=vector.tolist(),
            limit=k,
            query_filter=query_filter,
        ).points
        return [(hit.payload, float(hit.score)) for hit in hits]

    def close(self) -> None:
        """Release the Qdrant folder so another program can open it."""
        self.client.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Dense (vector) search over the chunks.")
    parser.add_argument("query", nargs="?", help="the question to search for")
    parser.add_argument("--build", action="store_true", help="build the vector index")
    parser.add_argument("--model", default=DEFAULT_MODEL, choices=MODELS, help="embedding model")
    parser.add_argument("-k", type=int, default=5, help="how many results to show")
    parser.add_argument("--scheme", default=None, help="only search one scheme, e.g. PM-KISAN")
    args = parser.parse_args()

    if args.build:
        build_index(args.model)
    if args.query:
        from src.retrieve.bm25 import print_results
        search = DenseSearch(args.model)
        print_results(search.search(args.query, k=args.k, scheme=args.scheme))
        search.close()
    if not args.build and not args.query:
        parser.print_help()


if __name__ == "__main__":
    main()