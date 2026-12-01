"""
extract.py - Step 1 of the offline pipeline: read the text of every PDF page.

HOW TO RUN (from the project folder, with (.venv) active):
    python -m src.ingest.extract

WHAT IT DOES:
    1. Opens every PDF in data/raw/
    2. Reads the text of each page with PyMuPDF
    3. Gives each page a quality label:
         "ok"      - the text looks fine
         "empty"   - (almost) no text: the page is a scanned image  -> needs OCR
         "garbled" - Telugu text with broken letter order (old fonts) -> needs OCR
    4. Saves one file per document: data/extracted/<doc_id>.jsonl
       (one line per page: {"doc_id", "page", "text", "quality", "source"})
    5. Prints a summary table at the end

Requirement covered: ING-5 (extract page by page; detect empty or garbled pages).
"""
import json
import re
from pathlib import Path

import pymupdf

RAW_DIR = Path("data/raw")              # original PDFs (never edited)
OUT_DIR = Path("data/extracted")        # where this script writes its output

MIN_CHARS = 50          # fewer real characters than this -> page counts as "empty"
GARBLED_SCORE = 0.02    # broken-Telugu score above this -> page counts as "garbled"
                        # (measured on our PDFs: good pages <= 0.017, garbled pages >= 0.026)

# Telugu Unicode block, and the "dependent vowel signs" (matras like ా ి ె ై) that
# must always come right after a consonant.
TELUGU_CHAR = re.compile("[\u0C00-\u0C7F]")
VOWEL_SIGN = "[\u0C3E-\u0C4C\u0C55\u0C56]"
VIRAMA = "\u0C4D"  # the halant (్)

# Letter sequences that never happen in correctly encoded Telugu:
#   - halant followed by a vowel sign            e.g. "బద్ాేలు"
#   - two vowel signs in a row (except ె + ౖ = ై)   e.g. "బాధ్ేత"
#   - a vowel sign at the start of a word         e.g. "ర ైతు" (should be "రైతు")
BROKEN_TELUGU = re.compile(
    VIRAMA + VOWEL_SIGN
    + "|(?!\u0C46\u0C56)" + VOWEL_SIGN + VOWEL_SIGN
    + "|(?:^|\\s)" + VOWEL_SIGN,
    re.MULTILINE,
)


def garbled_score(text: str) -> float:
    """Return the share of broken letter sequences among Telugu characters (0 = clean)."""
    telugu_count = len(TELUGU_CHAR.findall(text))
    if telugu_count < MIN_CHARS:
        return 0.0  # not enough Telugu on the page to judge
    return len(BROKEN_TELUGU.findall(text)) / telugu_count


def page_quality(text: str) -> str:
    """Label a page's text as 'ok', 'empty' or 'garbled'."""
    if len(text.strip()) < MIN_CHARS:
        return "empty"
    if garbled_score(text) > GARBLED_SCORE:
        return "garbled"
    return "ok"


def extract_pdf(pdf_path: Path) -> list[dict]:
    """Read every page of one PDF and return a list of page records."""
    doc_id = pdf_path.stem  # file name without ".pdf" = doc_id in corpus_catalogue.csv
    pages = []
    with pymupdf.open(pdf_path) as doc:
        for page_number, page in enumerate(doc, start=1):  # pages start at 1, like in a PDF viewer
            text = page.get_text()
            pages.append({
                "doc_id": doc_id,
                "page": page_number,
                "text": text,
                "quality": page_quality(text),
                "source": "pdf_text",   # later, ocr.py changes this to "ocr" for re-read pages
            })
    return pages


def save_pages(pages: list[dict], out_path: Path) -> None:
    """Write page records to a .jsonl file (one JSON object per line, UTF-8 for Telugu)."""
    with out_path.open("w", encoding="utf-8") as f:
        for record in pages:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pdf_files = sorted(RAW_DIR.glob("*.pdf"))
    print(f"Found {len(pdf_files)} PDFs in {RAW_DIR}\n")
    print(f"{'document':50} {'pages':>5} {'ok':>4} {'empty':>5} {'garbled':>7}")

    totals = {"ok": 0, "empty": 0, "garbled": 0}
    for pdf_path in pdf_files:
        pages = extract_pdf(pdf_path)
        save_pages(pages, OUT_DIR / f"{pdf_path.stem}.jsonl")
        counts = {q: sum(p["quality"] == q for p in pages) for q in totals}
        for q in totals:
            totals[q] += counts[q]
        print(f"{pdf_path.stem:50} {len(pages):>5} {counts['ok']:>4} {counts['empty']:>5} {counts['garbled']:>7}")

    print(f"\nTotal pages: ok={totals['ok']}, empty={totals['empty']}, garbled={totals['garbled']}")
    print(f"Pages that need OCR: {totals['empty'] + totals['garbled']}")
    print(f"Output written to {OUT_DIR}/")


if __name__ == "__main__":
    main()