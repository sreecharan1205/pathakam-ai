"""
ocr.py - Step 2 of the offline pipeline: re-read bad pages with OCR (Tesseract).

HOW TO RUN (after extract.py, from the project folder, with (.venv) active):
    python -m src.ingest.ocr

NEEDS:
    - Tesseract installed on Windows, with the Telugu language pack ("tel")
      (default location: C:\\Program Files\\Tesseract-OCR\\tesseract.exe)
    - pip packages: pytesseract, pillow

WHAT IT DOES:
    1. Reads every file in data/extracted/ (made by extract.py)
    2. Finds pages labelled "empty" or "garbled"
    3. Turns each of those pages into an image (300 dpi) and reads it with Tesseract
       using Telugu + English together ("tel+eng"), because GOs mix both languages
    4. Replaces the bad text with the OCR text and marks the page:
         "quality": "ocr", "source": "ocr"
    5. Saves the files back in place

It is safe to run again: pages already OCR'd are skipped, so a second run is fast.
Expect the first run to take roughly 10-30 minutes for ~160 pages on a laptop.

Requirement covered: ING-5 (route empty/garbled pages to OCR).
"""
import io
import json
import os
import shutil
import time
from pathlib import Path

import pymupdf
import pytesseract
from PIL import Image

RAW_DIR = Path("data/raw")
EXTRACTED_DIR = Path("data/extracted")

OCR_LANGUAGES = "tel+eng"   # Telugu and English models used together
OCR_DPI = 300               # image resolution; 300 is the usual sweet spot for OCR
NEEDS_OCR = {"empty", "garbled"}

# Where to find tesseract.exe: 1) TESSERACT_CMD environment variable,
# 2) the default Windows install folder, 3) anything already on PATH.
WINDOWS_DEFAULT = r"C:\Program Files\Tesseract-OCR\tesseract.exe"


def find_tesseract() -> str:
    """Return the path to the tesseract program, or stop with a clear message."""
    candidates = [os.environ.get("TESSERACT_CMD"), WINDOWS_DEFAULT, shutil.which("tesseract")]
    for path in candidates:
        if path and Path(path).exists():
            return path
    raise SystemExit(
        "Tesseract not found. Install it (with Telugu) or set TESSERACT_CMD to tesseract.exe."
    )


def check_languages() -> None:
    """Stop early with a clear message if the Telugu or English model is missing."""
    installed = set(pytesseract.get_languages(config=""))
    missing = [lang for lang in OCR_LANGUAGES.split("+") if lang not in installed]
    if missing:
        raise SystemExit(
            f"Tesseract language data missing: {missing}. Installed: {sorted(installed)}"
        )


def ocr_page(pdf: pymupdf.Document, page_number: int) -> str:
    """Render one PDF page (1-based number) to an image and return Tesseract's text."""
    page = pdf[page_number - 1]
    pixmap = page.get_pixmap(dpi=OCR_DPI)
    image = Image.open(io.BytesIO(pixmap.tobytes("png")))
    return pytesseract.image_to_string(image, lang=OCR_LANGUAGES)


def load_pages(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def save_pages(pages: list[dict], path: Path) -> None:
    with path.open("w", encoding="utf-8") as f:
        for record in pages:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


def main() -> None:
    pytesseract.pytesseract.tesseract_cmd = find_tesseract()
    check_languages()
    print(f"Using Tesseract {pytesseract.get_tesseract_version()} with '{OCR_LANGUAGES}'\n")

    total_done = 0
    for jsonl_path in sorted(EXTRACTED_DIR.glob("*.jsonl")):
        pages = load_pages(jsonl_path)
        to_fix = [p for p in pages if p["quality"] in NEEDS_OCR]
        if not to_fix:
            continue

        doc_id = jsonl_path.stem
        print(f"{doc_id}: OCR on {len(to_fix)} page(s) ...", flush=True)
        start = time.time()
        with pymupdf.open(RAW_DIR / f"{doc_id}.pdf") as pdf:
            for record in to_fix:
                record["text"] = ocr_page(pdf, record["page"])
                record["quality"] = "ocr"
                record["source"] = "ocr"
                total_done += 1
                save_pages(pages, jsonl_path)  # save after every page, so a crash loses little
        print(f"    done in {time.time() - start:.0f} s")

    print(f"\nOCR finished: {total_done} page(s) re-read. Files updated in {EXTRACTED_DIR}/")


if __name__ == "__main__":
    main()