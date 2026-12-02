"""
chunk.py - Step 4 of the offline pipeline: cut cleaned pages into passages ("chunks").

HOW TO RUN (after extract.py and ocr.py, from the project folder, with (.venv) active):
    python -m src.ingest.chunk                 # default size: about 350 words per chunk
    python -m src.ingest.chunk --words 250     # smaller chunks (for experiment E4)
    python -m src.ingest.chunk --words 450     # bigger chunks  (for experiment E4)

WHAT IT DOES:
    1. Reads data/corpus_catalogue.csv to get each document's scheme, language, dates, URL
    2. Reads every data/extracted/<doc_id>.jsonl and cleans it with clean.py
    3. Splits each page into chunks of about --words words:
         - a chunk never crosses a page boundary, so every chunk has ONE exact page to cite
         - a new chunk starts at a section heading when the current chunk is big enough
         - consecutive chunks on the same page overlap by OVERLAP_WORDS words, so a
           sentence cut at a boundary still appears whole in one of them
    4. Writes data/chunks/chunks.jsonl - one chunk per line, in the schema of section 9.3:
         chunk_id, doc_id, title, scheme, language, page, section, published,
         source_url, ocr, text
    5. Prints statistics (number of chunks, words per chunk)

Documents found in data/extracted but missing from the catalogue are skipped with a
WARNING, because without the catalogue a chunk cannot be cited properly.

Requirement covered: ING-7 (chunk along section headings into 200-500-word passages
with overlap, each with the metadata of section 9.3).
"""
import argparse
import csv
import json
import re
import statistics
from pathlib import Path

from src.ingest.clean import clean_document, load_pages

CATALOGUE = Path("data/corpus_catalogue.csv")
EXTRACTED_DIR = Path("data/extracted")
OUT_FILE = Path("data/chunks/chunks.jsonl")

DEFAULT_WORDS = 350      # target chunk size, inside the 200-500 range of ING-7
OVERLAP_WORDS = 40       # words repeated from the end of the previous chunk
MIN_CHUNK_WORDS = 100    # a page's last piece adding fewer NEW words than this is merged into the
                         # previous chunk (max ~450 words, still inside ING-7's 200-500). With 25,
                         # tails like "40 overlap words + 31 new" became separate chunks that
                         # out-ranked the full chunk and pushed it out as a "duplicate" (stress test)

# A line looks like a section heading if it is short and either numbered with digits and
# starts with a capital ("3. Eligibility", "3.2 Exclusions"), written in CAPITALS, or ends
# with a colon. List items like "iv) All pensioners ..." are NOT headings.
NUMBERED_HEADING = re.compile(r"^\s*\d{1,2}(?:\.\d{1,2})*[.)]?\s+[A-Z]")
MAX_HEADING_WORDS = 8


def is_heading(line: str) -> bool:
    """Guess whether a line is a section heading (English documents; Telugu rarely matches)."""
    line = line.strip()
    words = line.split()
    if not words or len(words) > MAX_HEADING_WORDS or line.endswith("."):
        return False
    if not any(sum(c.isalpha() for c in w) >= 3 for w in words):
        return False  # skip OCR junk like "'" or "i)"
    letters = [c for c in line if c.isalpha() and c.isascii()]
    all_caps = len(letters) >= 4 and all(c.isupper() for c in letters)
    short_label = line.endswith(":") and len(words) <= 6 and line[0].isupper()
    return bool(NUMBERED_HEADING.match(line)) or all_caps or short_label


def load_catalogue() -> dict[str, dict]:
    """Return {doc_id: catalogue row} from corpus_catalogue.csv."""
    with CATALOGUE.open(encoding="utf-8", newline="") as f:
        return {row["doc_id"].strip(): row for row in csv.DictReader(f)}


def split_long_line(line: str, max_words: int) -> list[str]:
    """Cut a single very long line (no line breaks) into pieces of at most max_words."""
    words = line.split()
    return [" ".join(words[i:i + max_words]) for i in range(0, len(words), max_words)]


def chunk_page(text: str, target_words: int, section: str) -> tuple[list[dict], str]:
    """
    Split one page's text into chunks. Returns (chunks, last section heading seen).
    Each chunk is {"text": ..., "section": ...}.
    """
    lines = []
    for line in text.splitlines():
        if line.strip():
            lines.extend(split_long_line(line.strip(), target_words))

    chunks, current, current_words = [], [], 0
    chunk_section = section

    def flush():
        nonlocal current, current_words
        if current:
            chunks.append({"text": "\n".join(current), "section": chunk_section})
            tail = " ".join(" ".join(current).split()[-OVERLAP_WORDS:])
            current, current_words = [tail], len(tail.split())   # start next chunk with overlap

    for line in lines:
        n = len(line.split())
        heading = is_heading(line)
        big_enough = current_words - OVERLAP_WORDS >= target_words // 2
        if current_words + n > target_words or (heading and big_enough):
            flush()
        if heading:
            section = line.strip().rstrip(":")
            if current_words <= OVERLAP_WORDS:     # a fresh chunk takes the new heading
                chunk_section = section
        current.append(line)
        current_words += n
        if current_words <= n + OVERLAP_WORDS:     # first real line of a fresh chunk
            chunk_section = section

    # last piece: keep it only if it adds more than the overlap; merge it if it is tiny
    if current and current_words > OVERLAP_WORDS:
        new_words = current_words - (OVERLAP_WORDS if chunks else 0)
        if chunks and new_words < MIN_CHUNK_WORDS:
            chunks[-1]["text"] += "\n" + "\n".join(current[1:])
        else:
            chunks.append({"text": "\n".join(current), "section": chunk_section})
    elif current and not chunks:
        chunks.append({"text": "\n".join(current), "section": chunk_section})
    return chunks, section


def chunk_document(pages: list[dict], meta: dict, target_words: int) -> list[dict]:
    """Clean and chunk one document; attach the section 9.3 metadata to every chunk."""
    cleaned, _ = clean_document(pages)
    records, section = [], ""
    for page in cleaned:
        if not page["text"].strip():
            continue
        page_chunks, section = chunk_page(page["text"], target_words, section)
        for n, chunk in enumerate(page_chunks, start=1):
            records.append({
                "chunk_id": f"{page['doc_id']}_p{page['page']:02d}_c{n:02d}",
                "doc_id": page["doc_id"],
                "title": meta["title"],
                "scheme": meta["scheme"],
                "language": meta["language"],
                "page": page["page"],
                "section": chunk["section"],
                "published": meta["published"],
                "source_url": meta["source_url"],
                "ocr": page.get("source") == "ocr",
                "text": chunk["text"],
            })
    return records


def main() -> None:
    parser = argparse.ArgumentParser(description="Chunk cleaned pages into passages.")
    parser.add_argument("--words", type=int, default=DEFAULT_WORDS, help="target words per chunk")
    args = parser.parse_args()

    catalogue = load_catalogue()
    all_chunks = []
    for path in sorted(EXTRACTED_DIR.glob("*.jsonl")):
        doc_id = path.stem
        if doc_id not in catalogue:
            print(f"WARNING: {doc_id} is not in {CATALOGUE} - skipped. Add a row for it.")
            continue
        all_chunks.extend(chunk_document(load_pages(path), catalogue[doc_id], args.words))

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    with OUT_FILE.open("w", encoding="utf-8") as f:
        for record in all_chunks:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    sizes = [len(c["text"].split()) for c in all_chunks]
    print(f"\nTarget size: {args.words} words, overlap: {OVERLAP_WORDS} words")
    print(f"Chunks written: {len(all_chunks)} from {len({c['doc_id'] for c in all_chunks})} documents")
    print(f"Words per chunk: min {min(sizes)}, median {statistics.median(sizes):.0f}, max {max(sizes)}")
    for lang in sorted({c["language"] for c in all_chunks}):
        print(f"  language={lang}: {sum(c['language'] == lang for c in all_chunks)} chunks")
    print(f"  from OCR pages: {sum(c['ocr'] for c in all_chunks)} chunks")
    print(f"Output: {OUT_FILE}")


if __name__ == "__main__":
    main()