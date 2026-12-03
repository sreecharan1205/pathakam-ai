"""
colab_embed.py - embed all chunks on Google Colab's free GPU instead of the laptop.

WHY: building the vector index needs minutes of heavy computing. On 1-2 Dec 2026 the laptop
switched itself off three times while doing it (even at 1 chunk at a time on 2 cores), so this
heavy step runs in the cloud. The laptop then only saves the finished vectors (no model needed).

HOW TO USE (about 5 minutes):
    1. Open https://colab.research.google.com and sign in with a Google account -> "New notebook".
    2. Menu "Runtime" -> "Change runtime type" -> choose "T4 GPU" -> "Save".
    3. Click the folder icon on the left -> the "upload" icon -> pick
       data\\chunks\\chunks.jsonl from the project folder. Wait until it appears in the list.
    4. Paste this WHOLE file into the first cell. To make the small model for the Streamlit
       deployment, change MODEL_KEY = "bge-m3" to MODEL_KEY = "e5-small" (below). Press Shift + Enter.
       It takes 1-3 minutes and then downloads "embeddings_<model>.jsonl" to your Downloads folder.
    5. Move that file into the project's data\\index\\ folder (replace the old one).
    6. On the laptop:   python -m src.retrieve.dense --build --model <model>   (bge-m3 or e5-small)
       It should say "402 chunks already embedded (cache), 0 to embed" and save the index
       in a few seconds, without loading the model.

The text and fingerprint (key) of each chunk are made EXACTLY as in src/retrieve/dense.py
(chunk_to_text and text_key); if those ever change, change them here too.
"""
import hashlib
import json

# Which model to embed with. Change MODEL_KEY to "e5-small" for the free Streamlit deployment
# (a 0.5 GB model instead of 2.3 GB). Must match MODELS in src/retrieve/dense.py.
MODEL_KEY = "bge-m3"
MODELS = {
    "bge-m3": {"name": "BAAI/bge-m3", "doc_prefix": "", "max_tokens": 1024},
    "e5-base": {"name": "intfloat/multilingual-e5-base", "doc_prefix": "passage: ", "max_tokens": 512},
    "e5-small": {"name": "intfloat/multilingual-e5-small", "doc_prefix": "passage: ", "max_tokens": 512},
}
MODEL_NAME = MODELS[MODEL_KEY]["name"]
MAX_TOKENS = MODELS[MODEL_KEY]["max_tokens"]
CHUNKS_FILE = "chunks.jsonl"
OUTPUT_FILE = f"embeddings_{MODEL_KEY}.jsonl"


def chunk_to_text(chunk: dict) -> str:          # same as dense.chunk_to_text
    return f"{chunk['title']}\n{chunk['section']}\n{chunk['text']}"


def text_key(text: str) -> str:                 # same as dense.text_key
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def embed_all(model, chunks: list[dict]) -> list[str]:
    """Return the cache lines ({"key", "vector"}) for every chunk."""
    texts = [MODELS[MODEL_KEY]["doc_prefix"] + chunk_to_text(c) for c in chunks]   # e5 needs "passage: "
    vectors = model.encode(texts, batch_size=16, normalize_embeddings=True, show_progress_bar=True)
    return [json.dumps({"key": text_key(t), "vector": [round(float(x), 6) for x in v]})
            for t, v in zip(texts, vectors)]


def main() -> None:
    from sentence_transformers import SentenceTransformer   # already installed on Colab

    with open(CHUNKS_FILE, encoding="utf-8") as f:
        chunks = [json.loads(line) for line in f if line.strip()]
    print(f"{len(chunks)} chunks loaded. Loading {MODEL_NAME} (about 1 minute)...")
    import torch
    if not torch.cuda.is_available():
        print("No GPU: it still works, but takes ~10 minutes. (Runtime -> Change runtime type -> T4 GPU)")
    model = SentenceTransformer(MODEL_NAME)     # uses the GPU automatically when there is one
    model.max_seq_length = MAX_TOKENS
    lines = embed_all(model, chunks)
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"Done: {len(lines)} vectors written to {OUTPUT_FILE}. Downloading...")

    from google.colab import files                           # only exists on Colab
    files.download(OUTPUT_FILE)


if __name__ == "__main__":
    main()
