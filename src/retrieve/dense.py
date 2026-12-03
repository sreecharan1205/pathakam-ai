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
    for ~400 chunks takes about 30-40 minutes with the slow-and-steady settings below. Progress is
    saved to data/index/embeddings_<model>.jsonl, so if the build stops (or the laptop
    crashes), just run the same command again and it continues where it stopped.

STORAGE: Qdrant in "local mode" - a folder on disk (data/index/qdrant), no server needed.
    Each model gets its own collection ("chunks_bge-m3", "chunks_e5-base"), so both can be
    compared. Only one program at a time can open this folder.

Requirement covered: RET-2 (dense retrieval with a multilingual model; compare two models),
QRY-5 (optional scheme filter).
"""
import argparse
import hashlib
import json
import os
import time
from pathlib import Path

from qdrant_client import QdrantClient, models

from src.retrieve.text_utils import load_chunks

# Both can be changed with environment variables, e.g. for the free Streamlit deployment, which
# has only 2.7 GB of memory: PATHAKAM_EMBEDDING_MODEL=e5-small, PATHAKAM_QDRANT_PATH=/tmp/qdrant
QDRANT_PATH = Path(os.getenv("PATHAKAM_QDRANT_PATH", "data/index/qdrant"))
ALL_SCHEMES = "Multiple"   # chunks tagged "Multiple" (budget speeches) pass every scheme filter

# The embedding models we compare (experiment E2). e5 models expect "query: " / "passage: "
# in front of the text; bge-m3 does not need anything.
MODELS = {
    "bge-m3": {"name": "BAAI/bge-m3", "query_prefix": "", "doc_prefix": ""},
    "e5-base": {"name": "intfloat/multilingual-e5-base", "query_prefix": "query: ", "doc_prefix": "passage: "},
    "e5-small": {"name": "intfloat/multilingual-e5-small", "query_prefix": "query: ", "doc_prefix": "passage: "},
}
DEFAULT_MODEL = os.getenv("PATHAKAM_EMBEDDING_MODEL", "bge-m3")
MAX_TOKENS = 1024        # longest input read (bge-m3); e5 models are capped at their own 512
# Gentle settings. On 1 Dec 2026 the laptop CRASHED twice while embedding: first with 8 chunks at
# a time on every core, then even with 2 at a time on half the cores (after ~1 minute). The same
# laptop ran 70 questions with these models for 35 minutes without trouble, so the cause is long
# periods of full CPU load (heat / power), not memory. So the build now runs slow and steady:
BATCH_SIZE = 1           # chunks embedded at once
CPU_THREADS = 2          # CPU cores used for embedding (PyTorch and the tokenizer)
SAVE_EVERY = 5           # write progress to the cache file after this many chunks
COOL_DOWN_SECONDS = 3    # rest after every SAVE_EVERY chunks so the CPU can cool down
# Cache of finished vectors (one JSON line per chunk). If the build stops for any reason, the next
# run only embeds what is missing; after re-chunking, unchanged chunks are not embedded again.
CACHE_DIR = Path("data/index")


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


def cache_file(model_key: str) -> Path:
    return CACHE_DIR / f"embeddings_{model_key}.jsonl"


def text_key(text: str) -> str:
    """A short fingerprint of the exact text, so a changed chunk is embedded again."""
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def load_cache(model_key: str) -> dict[str, list[float]]:
    """Vectors embedded earlier, by text fingerprint. A half-written last line is ignored."""
    cache = {}
    path = cache_file(model_key)
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
                cache[row["key"]] = row["vector"]
            except (json.JSONDecodeError, KeyError):
                pass                                    # the line being written when it stopped
    return cache


def embed_with_cache(model_key: str, texts: list[str], model=None) -> list[list[float]]:
    """Embed texts in small steps, saving progress; texts already in the cache are skipped."""
    cache = load_cache(model_key)
    keys = [text_key(t) for t in texts]
    todo = [i for i, k in enumerate(keys) if k not in cache]
    print(f"{len(texts) - len(todo)} chunks already embedded (cache), {len(todo)} to embed "
          f"({BATCH_SIZE} at a time, {CPU_THREADS} CPU threads)")
    if todo:
        # limit CPU use BEFORE PyTorch is loaded (these settings are read once, at import)
        for variable in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "RAYON_NUM_THREADS"):
            os.environ[variable] = str(CPU_THREADS)
        os.environ["TOKENIZERS_PARALLELISM"] = "false"  # the tokenizer otherwise uses every core
        try:
            import torch                                # comes with sentence-transformers
            torch.set_num_threads(CPU_THREADS)
        except ImportError:
            pass
        model = model or load_model(model_key)
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        path = cache_file(model_key)
        if path.exists() and not path.read_bytes().endswith(b"\n"):
            with path.open("a", encoding="utf-8") as f:
                f.write("\n")                          # end a line cut off by a crash
        start = time.time()
        for step in range(0, len(todo), SAVE_EVERY):
            group = todo[step:step + SAVE_EVERY]
            vectors = model.encode([texts[i] for i in group], batch_size=BATCH_SIZE,
                                   normalize_embeddings=True, show_progress_bar=False)
            with cache_file(model_key).open("a", encoding="utf-8") as f:
                for i, vector in zip(group, vectors):
                    cache[keys[i]] = [round(float(x), 6) for x in vector]
                    f.write(json.dumps({"key": keys[i], "vector": cache[keys[i]]}) + "\n")
            done = step + len(group)
            elapsed = time.time() - start
            print(f"  {done}/{len(todo)} embedded, about {elapsed / done * (len(todo) - done) / 60:.1f} min left",
                  flush=True)
            if done < len(todo):
                time.sleep(COOL_DOWN_SECONDS)
    return [cache[k] for k in keys]


def build_index(model_key: str, model=None) -> None:
    """Embed every chunk (resuming from the cache) and (re)create this model's Qdrant collection."""
    chunks = load_chunks()
    prefix = MODELS[model_key]["doc_prefix"]
    print(f"Embedding {len(chunks)} chunks with {MODELS[model_key]['name']} ...")
    vectors = embed_with_cache(model_key, [prefix + chunk_to_text(c) for c in chunks], model)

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
            models.PointStruct(id=i, vector=vector, payload=chunk)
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