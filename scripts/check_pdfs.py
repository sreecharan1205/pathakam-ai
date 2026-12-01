"""For every PDF in data/raw, count pages that have almost no text (likely scanned)."""
from pathlib import Path

import pymupdf

raw_folder = Path("data/raw")
MIN_CHARS = 50  # a page with fewer characters than this is treated as "no text"

for pdf_path in sorted(raw_folder.glob("*.pdf")):
    doc = pymupdf.open(pdf_path)
    empty_pages = 0
    for page in doc:
        text = page.get_text()
        if len(text.strip()) < MIN_CHARS:
            empty_pages += 1
    print(f"{pdf_path.name}: {doc.page_count} pages, {empty_pages} with almost no text")
    doc.close()