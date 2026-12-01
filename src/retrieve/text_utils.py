"""
text_utils.py - shared helpers for search: load chunks, and turn text into search tokens.

USED BY: bm25.py (keyword search) and later hybrid.py / evaluation scripts.
You can try the tokenizer on its own:
    python -m src.retrieve.text_utils "PM-KISAN పథకంలో రైతులకు రూ.6,000 ఇస్తారు"

TOKENISATION (how text is cut into searchable words):
    1. Normalise Telugu with the Indic NLP Library (same letters stored the same way),
       remove invisible characters, lowercase English
    2. Split into words with the Indic NLP tokenizer; drop punctuation
    3. Numbers: remove thousands commas, so "6,000" and "6000" match
    4. Telugu: also add a light "stem" - the word without common endings
       (e.g. పథకంలో / పథకానికి / పథకం all give the stem పథక), because Telugu attaches
       case endings to words and plain word matching would miss them

Requirement covered: RET-1 (BM25 with Telugu-aware tokenisation).
"""
import json
import re
import sys
from pathlib import Path

from indicnlp.normalize.indic_normalize import IndicNormalizerFactory
from indicnlp.tokenize import indic_tokenize

from src.ingest.clean import normalise_text

CHUNKS_FILE = Path("data/chunks/chunks.jsonl")

_telugu_normalizer = IndicNormalizerFactory().get_normalizer("te")
TELUGU_WORD = re.compile("[\u0C00-\u0C7F]")
HAS_LETTER_OR_DIGIT = re.compile(r"\w")

# Common Telugu endings (case markers, plurals, postpositions), longest first.
TELUGU_SUFFIXES = sorted(
    ["లోని", "లో", "లకు", "లను", "లతో", "లలో", "లు", "కు", "కి", "ను", "ని", "తో", "గా",
     "పై", "ానికి", "ాన్ని", "ాలు", "ాల", "నికి", "ల్లో", "వారు", "దారులు"],
    key=len, reverse=True,
)
TELUGU_FINAL_MARKS = ("ం", "ు", "ి", "ా", "ె")   # endings that vary between word forms


def telugu_stem(word: str) -> str:
    """Strip one common ending, then a final vowel mark: పథకంలో -> పథకం -> పథక."""
    for suffix in TELUGU_SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= 2:
            word = word[: -len(suffix)]
            break
    if len(word) > 2 and word.endswith(TELUGU_FINAL_MARKS):
        word = word[:-1]
    return word


def tokenize(text: str) -> list[str]:
    """Turn any Telugu/English/mixed text into a list of search tokens."""
    text = _telugu_normalizer.normalize(normalise_text(text)).lower()
    text = re.sub(r"(?<=\d),(?=\d)", "", text)                # 6,000 -> 6000
    tokens = []
    for word in indic_tokenize.trivial_tokenize(text, lang="te"):
        if not HAS_LETTER_OR_DIGIT.search(word):
            continue                                          # skip punctuation
        tokens.append(word)
        if TELUGU_WORD.search(word):
            stem = telugu_stem(word)
            if stem != word:
                tokens.append(stem)
    return tokens


def load_chunks(path: Path = CHUNKS_FILE) -> list[dict]:
    """Load all chunks made by chunk.py."""
    if not path.exists():
        raise SystemExit(f"{path} not found. Run: python scripts/build_index.py")
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]


if __name__ == "__main__":
    print(tokenize(" ".join(sys.argv[1:]) or "PM-KISAN పథకంలో రైతులకు రూ.6,000 ఇస్తారు"))