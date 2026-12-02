"""
schemes.py - recognise which scheme a question is about, and add cross-language search words.

USED BY: answer.py (before retrieval). Tested in tests/test_ingest_and_retrieve.py.

HOW TO TRY IT (from the project folder, with (.venv) active):
    python -m src.retrieve.schemes "kalyan laxmi amount"
    python -m src.retrieve.schemes "వృద్ధాప్య పింఛను ఎంత ఇస్తారు?"

WHY THIS EXISTS (found in the 1 Dec 2026 stress test):
    1. Misspelled scheme names ("kalyan laxmi", "aasra", "pmkisan") matched the wrong documents.
       -> SCHEME_ALIASES lists the common spellings in English letters and Telugu script.
    2. A Telugu question about a scheme whose documents are in English (most GOs) shared almost
       no words with them, so BM25 could not find them ("వృద్ధాప్య పింఛను" vs "Old Age pension").
       -> expansion_variant() builds one extra search query with the scheme's English and Telugu
          names plus English/Telugu translations of a few key words (GLOSSARY).
    3. If a question names exactly ONE scheme, answer.py searches only that scheme's documents
       (plus the budget speeches, which cover every scheme). This is the automatic version of
       the optional scheme filter (QRY-5). With no scheme name, topic words are used instead
       ("my daughter is getting married" -> Kalyana Lakshmi; "hospital" -> Aarogyasri + PM-JAY).
    4. answer.py also uses detect_topic_schemes() to decide the refusal threshold: a question
       about a scheme we cover always reaches the LLM, which replies NO_ANSWER if unsupported.
"""
import re
import sys

# canonical scheme name (as in corpus_catalogue.csv) -> (English names, Telugu names, other spellings)
SCHEME_ALIASES = {
    "PM-KISAN": (
        ["PM-KISAN", "Kisan Samman Nidhi"],
        ["పీఎం కిసాన్", "పిఎం కిసాన్", "కిసాన్ సమ్మాన్"],
        ["pm kisan", "pmkisan", "pm-kisan", "kisan samman", "kissan"],
    ),
    "PM-JAY": (
        ["Ayushman Bharat PM-JAY"],
        ["ఆయుష్మాన్ భారత్"],
        ["pmjay", "pm-jay", "pm jay", "ayushman", "ayushmaan", "abpmjay"],
    ),
    "Rythu Bharosa": (
        ["Rythu Bharosa", "Rythu Bandhu"],
        ["రైతు భరోసా", "రైతు బంధు", "రైతుబంధు", "రైతుభరోసా"],
        ["rythu bharosa", "raithu bharosa", "rythubharosa", "rythu bandhu", "raithu bandhu",
         "rythubandhu", "rythu barosa", "raitu bharosa"],
    ),
    "Cheyutha Pension": (
        ["Aasara pension", "Cheyutha pension"],
        ["ఆసరా", "చేయూత", "పింఛను", "పింఛన్", "పెన్షన్"],
        ["aasara", "asara", "aasra", "asra", "cheyutha", "cheyuta", "pension", "pensions",
         "pinchanu", "pinchan"],
    ),
    "Aarogyasri": (
        ["Rajiv Aarogyasri"],
        ["ఆరోగ్యశ్రీ", "ఆరోగ్య శ్రీ"],
        ["aarogyasri", "arogyasri", "aarogya sri", "arogya sri", "aarogyasree"],
    ),
    "Kalyana Lakshmi / Shaadi Mubarak": (
        ["Kalyana Lakshmi", "Shaadi Mubarak"],
        ["కళ్యాణ లక్ష్మి", "కళ్యాణలక్ష్మి", "కల్యాణ లక్ష్మి", "షాదీ ముబారక్"],
        ["kalyana lakshmi", "kalyan lakshmi", "kalyana laxmi", "kalyan laxmi", "kalyanalakshmi",
         "shaadi mubarak", "shadi mubarak", "shaadi mubaarak"],
    ),
    "Indiramma Indlu": (
        ["Indiramma Indlu housing"],
        ["ఇందిరమ్మ"],
        ["indiramma", "indiramma indlu", "indiramma illu", "indiramma house"],
    ),
    "Gruha Jyothi": (
        ["Gruha Jyothi", "Gruhajyothi"],
        ["గృహ జ్యోతి", "గృహజ్యోతి"],
        ["gruha jyothi", "gruhajyothi", "gruha jyoti", "griha jyothi", "gruha jyothy"],
    ),
    "Mahalakshmi": (
        ["Mahalakshmi"],
        ["మహాలక్ష్మి", "మహా లక్ష్మి"],
        ["mahalakshmi", "mahalaxmi", "maha lakshmi"],
    ),
}

# Topic words: no scheme is NAMED, but the topic points to one or two schemes we cover
# ("My daughter is getting married..." -> Kalyana Lakshmi). Used when no scheme name is found.
SCHEME_TOPICS = {
    "Kalyana Lakshmi / Shaadi Mubarak": ["marriage", "married", "marry", "wedding", "bride",
                                         "పెళ్లి", "పెళ్ళి", "వివాహ", "pelli"],
    "Mahalakshmi": ["free bus", "bus travel", "bus ticket", "బస్సు", "gas cylinder", "గ్యాస్"],
    "Gruha Jyothi": ["free electricity", "free current", "free power", "electricity bill",
                     "current bill", "విద్యుత్", "కరెంట్"],
    "Indiramma Indlu": ["house", "housing", "build a home", "ఇల్లు", "ఇళ్ళు", "ఇళ్లు", "ఇండ్లు"],
    "Aarogyasri": ["hospital", "treatment", "surgery", "health insurance", "ఆసుపత్రి", "చికిత్స"],
    "PM-JAY": ["hospital", "treatment", "surgery", "health insurance", "ఆసుపత్రి", "చికిత్స"],
    "PM-KISAN": ["farmer", "farm land", "రైతు", "raithu", "rythu"],
    "Rythu Bharosa": ["farmer", "farm land", "per acre", "రైతు", "ఎకరా", "raithu", "rythu"],
    "Cheyutha Pension": ["widow", "old age", "disabled", "beedi", "వితంతు", "వృద్ధాప్య", "వికలాంగ", "బీడీ"],
}

# English word(s) <-> Telugu stem(s); a match on either side adds the other side to the search.
GLOSSARY = [
    ("old age", "వృద్ధాప్య"),
    ("widow", "వితంతు"),
    ("disabled", "వికలాంగ దివ్యాంగ"),
    ("beedi", "బీడీ"),
    ("weaver", "చేనేత"),
    ("pension", "పింఛను"),
    ("per acre", "ఎకరా"),
    ("farmer", "రైతు"),
    ("women", "మహిళ"),
    ("free", "ఉచిత"),
    ("house", "ఇల్లు ఇండ్లు గృహ"),
    ("marriage", "వివాహ పెళ్లి"),
    ("electricity", "విద్యుత్"),
    ("bus", "బస్సు"),
    ("gas cylinder", "గ్యాస్ సిలిండర్"),
    ("eligible", "అర్హ"),
    ("documents", "పత్రాలు"),
    ("apply", "దరఖాస్తు"),
    ("treatment", "చికిత్స వైద్య"),
    ("hospital", "ఆసుపత్రి"),
    ("land", "భూమి"),
    ("instalment", "విడత"),
    ("installment", "విడత"),
    ("income", "ఆదాయ"),
    ("age", "వయసు వయస్సు"),
]

ALL_SCHEMES = "Multiple"   # budget speeches; they pass every scheme filter


def _alias_pattern(alias: str) -> re.Pattern:
    """Whole-word match for Latin aliases; plain substring for Telugu (it has suffixes glued on)."""
    if re.search("[A-Za-z]", alias):
        return re.compile(r"(?<![A-Za-z])" + re.escape(alias).replace(r"\ ", r"[\s-]*") + r"(?![A-Za-z])",
                          re.IGNORECASE)
    return re.compile(re.escape(alias))


ALIAS_PATTERNS = {
    scheme: [_alias_pattern(a) for group in names for a in group]
    for scheme, names in SCHEME_ALIASES.items()
}
TOPIC_PATTERNS = {scheme: [_alias_pattern(w) for w in words] for scheme, words in SCHEME_TOPICS.items()}


def detect_schemes(question: str) -> list[str]:
    """Return the schemes named in the question, in catalogue spelling (may be empty)."""
    return [s for s, patterns in ALIAS_PATTERNS.items() if any(p.search(question) for p in patterns)]


def detect_topic_schemes(question: str) -> list[str]:
    """Schemes the question is ABOUT: the named ones, or else the ones its topic words point to."""
    named = detect_schemes(question)
    if named:
        return named
    return [s for s, patterns in TOPIC_PATTERNS.items() if any(p.search(question) for p in patterns)]


def expansion_variant(question: str) -> str | None:
    """One extra search query: scheme names in both languages + glossary translations."""
    words = []
    for scheme in detect_topic_schemes(question):
        english, telugu, _ = SCHEME_ALIASES[scheme]
        words += english[:1] + telugu[:1]
    lower = question.lower()
    for english, telugu in GLOSSARY:
        if re.search(r"(?<![a-z])" + english + r"(?:s|es)?(?![a-z])", lower) or any(
                t in question for t in telugu.split()):
            words += [english, telugu]
    return " ".join(dict.fromkeys(words)) or None      # dict.fromkeys = remove repeats, keep order


def auto_scheme_filter(question: str) -> str | None:
    """The scheme to filter on when the question is about exactly one scheme, else None."""
    schemes = detect_topic_schemes(question)
    return schemes[0] if len(schemes) == 1 else None


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "kalyan laxmi amount"
    print(f"schemes named: {detect_schemes(q)}   about: {detect_topic_schemes(q)}")
    print(f"auto filter:   {auto_scheme_filter(q)}")
    print(f"extra query:   {expansion_variant(q)}")
