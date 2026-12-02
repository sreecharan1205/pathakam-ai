"""
clean.py - Step 3 of the offline pipeline: clean page text before chunking.

HOW TO USE:
    This file is mainly a toolbox used by chunk.py (clean_document is called for every
    document). You can also run it on its own to preview what it removes:
        python -m src.ingest.clean

WHAT IT DOES TO EACH DOCUMENT:
    1. Unicode NFC normalisation - the same Telugu letter is always stored the same way
    2. Removes invisible characters (zero-width joiners/non-joiners, BOM, soft hyphens)
       that OCR inserts inside Telugu words and that would break keyword search
    3. Removes page-number lines: "Page 3 of 12", "3 | P a g e", "- 3 -" anywhere on a page,
       and a bare number like "12" only when it is a page's first or last line
       (inside a page, a bare number is usually a table serial number, so it is kept)
    4. Removes repeated headers/footers: a line that appears at the top or bottom of
       at least half of the pages (documents with 3+ pages)
    5. Re-joins English words split across lines with a hyphen ("imple-\\nmentation")
    6. Tidies whitespace (no trailing spaces, at most one blank line in a row)

Requirement covered: ING-6 (Unicode normalisation; remove repeated headers and footers).
"""
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

EXTRACTED_DIR = Path("data/extracted")

# Zero-width space, zero-width non-joiner, zero-width joiner, BOM, soft hyphen
INVISIBLE_CHARS = re.compile("[" + "".join(chr(c) for c in (0x200B, 0x200C, 0x200D, 0xFEFF, 0x00AD)) + "]")

# A line that is clearly a page number wherever it appears on the page.
PAGE_NUMBER_LINE = re.compile(
    r"^\s*(?:"
    r"page\s*\d{1,3}(?:\s*(?:of|/)\s*\d{1,3})?"    # "Page 3", "Page 3 of 12", "page 3/12"
    r"|\d{1,3}\s*(?:of|/)\s*\d{1,3}"                # "3 of 12", "3/12"
    r"|\d{1,3}\s*\|\s*p\s*a\s*g\s*e"                # "3 | P a g e"
    r"|[-–—]\s*\d{1,3}\s*[-–—]"                     # "- 3 -"
    r")\s*$",
    re.IGNORECASE,
)
# A line that is only a number ("12"). Removed ONLY at the top/bottom edge of a page,
# because inside a page it is usually a table serial number (S.No. 1, 2, 3 ...).
BARE_NUMBER_LINE = re.compile(r"^\s*\d{1,3}\s*$")

# Printed web pages start with the site's menu ("About", "Contact Us", "Tenders"...), one item per line.
# In the Aarogyasri page this pushed the real text past the reranker's 256-token window, so the
# "Rs. 10 lakhs" sentence was never read (stress test, 1 Dec 2026).
URL_LINE = re.compile(r"^\s*\(?\s*https?://\S+\s*\)?\s*$")     # a line that is only a link
WEB_PAGE_MIN_URL_LINES = 3   # a page with this many link-only lines is treated as a printed web page
MENU_RUN = 8                 # this many short lines in a row on such a page = a navigation menu
MENU_ITEM = re.compile(r"^.{1,40}(?<![.!?।])$")                     # short, not ending a sentence

EDGE_LINES = 3            # how many lines at the top and bottom of a page count as header/footer
REPEAT_SHARE = 0.5        # a header/footer must appear on at least this share of pages
MIN_PAGES_FOR_REPEATS = 3


def normalise_text(text: str) -> str:
    """Steps 1-2: NFC normalisation and removal of invisible characters."""
    text = unicodedata.normalize("NFC", text)
    return INVISIBLE_CHARS.sub("", text)


def line_key(line: str) -> str:
    """Compare lines ignoring digits and spacing, so 'Page 3' and 'Page 4' count as the same."""
    return re.sub(r"\s+", " ", re.sub(r"\d+", "#", line.strip().lower()))


def find_repeated_lines(pages_lines: list[list[str]]) -> set[str]:
    """Step 4: return the keys of lines that repeat at the edges of many pages."""
    if len(pages_lines) < MIN_PAGES_FOR_REPEATS:
        return set()
    counts = Counter()
    for lines in pages_lines:
        non_empty = [l for l in lines if l.strip()]
        edges = non_empty[:EDGE_LINES] + non_empty[-EDGE_LINES:]
        counts.update({line_key(l) for l in edges})
    needed = max(MIN_PAGES_FOR_REPEATS, int(len(pages_lines) * REPEAT_SHARE))
    return {key for key, n in counts.items() if n >= needed and key not in {"", "#"}}


def tidy_whitespace(text: str) -> str:
    """Steps 5-6: join hyphenated English line breaks and tidy spaces/blank lines."""
    text = re.sub(r"([A-Za-z])-\n([a-z])", r"\1\2", text)      # imple-\nmentation -> implementation
    text = re.sub(r"[ \t]+", " ", text)                          # many spaces -> one space
    text = re.sub(r" *\n *", "\n", text)                         # no spaces around line breaks
    text = re.sub(r"\n{3,}", "\n\n", text)                       # at most one blank line in a row
    return text.strip()


def remove_web_menus(lines: list[str]) -> list[str]:
    """On a printed web page, drop link-only lines and runs of MENU_RUN+ short menu-like lines.
    Pages of PDFs (GOs, guidelines) are left alone: their tables also have many short lines."""
    if sum(bool(URL_LINE.match(line)) for line in lines) < WEB_PAGE_MIN_URL_LINES:
        return lines
    lines = [line for line in lines if not URL_LINE.match(line)]
    kept, run = [], []
    for line in lines + [""]:                       # "" at the end flushes the last run
        if line.strip() and MENU_ITEM.match(line.strip()) and len(line.split()) <= 4:
            run.append(line)
            continue
        if len(run) < MENU_RUN:
            kept.extend(run)                        # a few short lines: keep (titles, labels)
        run = []
        kept.append(line)
    return kept[:-1]


def clean_document(pages: list[dict]) -> tuple[list[dict], int]:
    """Clean all pages of one document. Returns (cleaned pages, number of lines removed)."""
    pages_lines = [remove_web_menus(normalise_text(p["text"]).splitlines()) for p in pages]
    repeated = find_repeated_lines(pages_lines)

    cleaned, removed = [], 0
    for page, lines in zip(pages, pages_lines):
        non_empty = [i for i, l in enumerate(lines) if l.strip()]
        edge_positions = set(non_empty[:1] + non_empty[-1:])  # first and last real line
        kept = []
        for i, line in enumerate(lines):
            is_page_number = PAGE_NUMBER_LINE.match(line) or (
                i in edge_positions and BARE_NUMBER_LINE.match(line)
            )
            is_repeated = line.strip() and line_key(line) in repeated
            if is_page_number or is_repeated:
                removed += 1
                continue
            kept.append(line)
        cleaned.append({**page, "text": tidy_whitespace("\n".join(kept))})
    return cleaned, removed


def load_pages(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def main() -> None:
    """Preview only: show how many lines would be removed per document (writes nothing)."""
    print(f"{'document':50} {'removed lines':>13}  repeated headers/footers found")
    for path in sorted(EXTRACTED_DIR.glob("*.jsonl")):
        pages = load_pages(path)
        _, removed = clean_document(pages)
        repeated = find_repeated_lines([normalise_text(p["text"]).splitlines() for p in pages])
        print(f"{path.stem:50} {removed:>13}  {sorted(repeated)[:3]}")


if __name__ == "__main__":
    main()