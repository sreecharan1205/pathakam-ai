"""
build_index.py - ONE command that rebuilds everything from the raw PDFs.

HOW TO RUN (from the project folder, with (.venv) active):
    python scripts/build_index.py              # normal run: only new or changed PDFs are re-read
    python scripts/build_index.py --rebuild    # re-read every PDF from scratch (slow: full OCR)
    python scripts/build_index.py --words 250  # choose the chunk size (experiment E4)
    python scripts/build_index.py --skip-index # stop after chunking (quick check of the chunks)

STAGES:
    1. extract  - read text from each PDF page, label pages ok/empty/garbled  (src/ingest/extract.py)
                  A PDF is re-read only if it is new, or changed since it was last extracted,
                  so the slow OCR work is not thrown away on every run.
    2. ocr      - re-read empty/garbled pages with Tesseract (tel+eng)         (src/ingest/ocr.py)
    3. chunk    - clean pages and cut them into passages -> data/chunks/chunks.jsonl
                                                                                (src/ingest/chunk.py)
    4. index    - embed every chunk with bge-m3 into the Qdrant vector index (src/retrieve/dense.py)
                  (about 7-8 minutes on a laptop CPU; BM25 is rebuilt in memory at start-up)

Requirement covered: ING-8 (one command rebuilds chunks and indexes from the raw documents).
"""
import argparse
import sys
import time
from pathlib import Path

# Make "src" importable when this file is run as  python scripts/build_index.py
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.ingest import chunk, ocr  # noqa: E402
from src.retrieve import dense  # noqa: E402
from src.ingest.extract import OUT_DIR, RAW_DIR, extract_pdf, save_pages  # noqa: E402


def stage_extract(rebuild: bool) -> None:
    """Extract only PDFs that are new or newer than their extracted file (or all with --rebuild)."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    done = 0
    for pdf_path in sorted(RAW_DIR.glob("*.pdf")):
        out_path = OUT_DIR / f"{pdf_path.stem}.jsonl"
        up_to_date = out_path.exists() and out_path.stat().st_mtime >= pdf_path.stat().st_mtime
        if up_to_date and not rebuild:
            continue
        save_pages(extract_pdf(pdf_path), out_path)
        print(f"  extracted {pdf_path.name}")
        done += 1
    print(f"  {done} PDF(s) extracted, others already up to date")


def run_stage(name: str, func) -> None:
    print(f"\n=== {name} ===")
    start = time.time()
    func()
    print(f"=== {name} finished in {time.time() - start:.1f} s ===")


def main() -> None:
    parser = argparse.ArgumentParser(description="Rebuild chunks (and later the indexes) from data/raw.")
    parser.add_argument("--rebuild", action="store_true", help="re-extract every PDF (redoes all OCR)")
    parser.add_argument("--words", type=int, default=chunk.DEFAULT_WORDS, help="target words per chunk")
    parser.add_argument("--model", default=dense.DEFAULT_MODEL, choices=sorted(dense.MODELS),
                        help="embedding model for the dense index")
    parser.add_argument("--skip-index", action="store_true", help="stop after chunking")
    args = parser.parse_args()

    run_stage("1. extract", lambda: stage_extract(args.rebuild))
    run_stage("2. ocr", ocr.main)
    sys.argv = [sys.argv[0], "--words", str(args.words)]   # pass the chunk size on to chunk.py
    run_stage("3. chunk", chunk.main)
    if args.skip_index:
        print("\nSkipped the index. Search still uses the OLD index until you rebuild it.")
        return
    run_stage("4. dense index", lambda: dense.build_index(args.model))
    print("\nAll stages done. (BM25 needs no index file: it is built in memory at start-up.)")


if __name__ == "__main__":
    main()