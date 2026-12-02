"""
transliterate.py - understand what kind of question was asked, and turn romanized Telugu
("PM-KISAN lo enta dabbu vastundi?") into Telugu script ("PM-KISAN లో ఎంత డబ్బు వస్తుంది?").

HOW TO TRY IT (from the project folder, with (.venv) active):
    python -m src.retrieve.transliterate "PM-KISAN lo enta dabbu vastundi?"
    python -m src.retrieve.transliterate "Aasara pension ki arhata emiti"

QUERY TYPES (QRY-1), decided from the letters and words used:
    "telugu"           only Telugu script
    "english"          only Latin letters, no Telugu words
    "romanized_telugu" Latin letters, but with Telugu words like "lo", "enta", "ela", "kavali"
    "code_mixed"       Telugu script mixed with English words ("apply చేయాలి", "last date ఎప్పుడు")
    (Out-of-scope questions are caught later by the refusal threshold, not here.)

TRANSLITERATION (QRY-2) - romanized Telugu has no fixed spelling ("enta"/"entha",
"rythu"/"raithu"), so two methods are combined, word by word:
    1. A small dictionary of common question words and scheme words (most reliable)
    2. Otherwise a rule-based converter (indic-transliteration, "optitrans_dravidian" scheme)
       plus a fix that turns n/m before a consonant into the anusvara (ం), as Telugu spells it
    English words are kept as they are: a short list of document words (pension, eKYC, lakh...)
    plus ~14,000 common English words from english_words.txt ("age", "treatment", "hospital").
    The search then uses BOTH the original and the Telugu-script version of the question.

NOTE: the requirements document suggests AI4Bharat IndicXlit; it needs fairseq, which is hard
to install on Windows, so the document's "rule-based fallback" is used. This is a recorded
decision and a known limitation (unusual spellings may transliterate imperfectly).

Requirements covered: QRY-1 (detect query type), QRY-2 (transliterate romanized Telugu).
"""
import re
import sys
from pathlib import Path

from indic_transliteration import sanscript
from indic_transliteration.sanscript import transliterate as convert

TELUGU_LETTER = re.compile("[\u0C00-\u0C7F]")
LATIN_LETTER = re.compile("[A-Za-z]")
LATIN_WORD = re.compile(r"[A-Za-z]+")

# Common romanized spellings -> Telugu script (question words + scheme vocabulary).
DICTIONARY = {
    "enta": "ఎంత", "entha": "ఎంత", "dabbu": "డబ్బు", "vastundi": "వస్తుంది", "vasthundi": "వస్తుంది",
    "istaru": "ఇస్తారు", "isthaaru": "ఇస్తారు", "istharu": "ఇస్తారు", "ekkada": "ఎక్కడ",
    "ela": "ఎలా", "elaa": "ఎలా", "emiti": "ఏమిటి", "enti": "ఏంటి", "evaru": "ఎవరు",
    "eppudu": "ఎప్పుడు", "enduku": "ఎందుకు", "kavali": "కావాలి", "kaavali": "కావాలి",
    "kavalsina": "కావాల్సిన", "cheyali": "చేయాలి", "cheyyali": "చేయాలి", "pondali": "పొందాలి",
    "undi": "ఉంది", "unnayi": "ఉన్నాయి", "ledu": "లేదు", "avunu": "అవును", "arhata": "అర్హత",
    "arhatha": "అర్హత", "arhulu": "అర్హులు", "patralu": "పత్రాలు", "darakastu": "దరఖాస్తు",
    "dharakastu": "దరఖాస్తు", "vayasu": "వయసు", "pathakam": "పథకం", "padhakam": "పథకం",
    "prabhutvam": "ప్రభుత్వం", "raithu": "రైతు", "rythu": "రైతు", "raitu": "రైతు",
    "raithulu": "రైతులు", "rythulu": "రైతులు", "bharosa": "భరోసా", "bandhu": "బంధు",
    "ekaraniki": "ఎకరానికి", "ekaram": "ఎకరం", "rupayalu": "రూపాయలు", "nelaku": "నెలకు",
    "pinchanu": "పింఛను", "pinchan": "పింఛను", "vruddhapya": "వృద్ధాప్య", "vithanthu": "వితంతు",
    "vikalangulu": "వికలాంగులు", "illu": "ఇల్లు", "indlu": "ఇండ్లు", "pelli": "పెళ్లి",
    "ammayi": "అమ్మాయి", "uchita": "ఉచిత", "vidyut": "విద్యుత్", "telangana": "తెలంగాణ",
    "aarogyasri": "ఆరోగ్యశ్రీ", "arogyasri": "ఆరోగ్యశ్రీ", "kalyana": "కళ్యాణ", "lakshmi": "లక్ష్మి",
    "shaadi": "షాదీ", "mubarak": "ముబారక్", "gruha": "గృహ", "jyothi": "జ్యోతి",
    "mahalakshmi": "మహాలక్ష్మి", "cheyutha": "చేయూత", "aasara": "ఆసరా", "asara": "ఆసరా",
    "indiramma": "ఇందిరమ్మ", "rasheed": "రశీదు", "ration": "రేషన్", "aadhaar": "ఆధార్",
    "aadhar": "ఆధార్", "nenu": "నేను", "naaku": "నాకు", "naku": "నాకు", "maaku": "మాకు",
    "vastunda": "వస్తుందా", "ekkuva": "ఎక్కువ", "takkuva": "తక్కువ", "vadithe": "వాడితే",
    "emavutundi": "ఏమవుతుంది", "ippudu": "ఇప్పుడు", "inka": "ఇంకా", "kuda": "కూడా",
    # added after the 1 Dec 2026 stress test (words that the rules spelled wrongly)
    "dabbulu": "డబ్బులు", "enni": "ఎన్ని", "unte": "ఉంటే", "untadi": "ఉంటుంది", "untundi": "ఉంటుంది",
    "vasthe": "వస్తే", "vaste": "వస్తే", "chesthe": "చేస్తే", "cheste": "చేస్తే", "aithe": "అయితే",
    "ayithe": "అయితే", "kosam": "కోసం", "evariki": "ఎవరికి", "ivvaru": "ఇవ్వరు", "meeru": "మీరు",
    "ledha": "లేదా", "leda": "లేదా", "avuna": "అవునా", "ammaki": "అమ్మాయికి", "rendu": "రెండు",
    "ekaralu": "ఎకరాలు", "ekaraku": "ఎకరాకు", "bhumi": "భూమి", "bhoomi": "భూమి",
    "varaku": "వరకు", "sahayam": "సహాయం", "aarthika": "ఆర్థిక", "arthika": "ఆర్థిక",
    "mahila": "మహిళ", "mahilalu": "మహిళలు", "mahilalaku": "మహిళలకు", "uchitha": "ఉచిత",
    "uchitam": "ఉచితం", "uchitham": "ఉచితం", "vaidyam": "వైద్యం", "chikitsa": "చికిత్స",
    "vidhava": "వితంతు", "vitantu": "వితంతు", "vithanthuvulu": "వితంతువులు", "vitantuvulu": "వితంతువులు",
    "vayassu": "వయసు", "vastayi": "వస్తాయి", "vasthayi": "వస్తాయి", "sambandhinchi": "సంబంధించి", "gurinchi": "గురించి",
    "cheppandi": "చెప్పండి", "telusa": "తెలుసా", "ravali": "రావాలి", "radu": "రాదు", "raadu": "రాదు",
    "vachindi": "వచ్చింది", "raledu": "రాలేదు", "intlo": "ఇంట్లో", "inti": "ఇంటి", "kutumbam": "కుటుంబం",
    "kutumbaniki": "కుటుంబానికి", "samvatsaraniki": "సంవత్సరానికి", "nelalu": "నెలలు",
    "vidatalu": "విడతలు", "vidatha": "విడత", "pathakaniki": "పథకానికి", "lakshala": "లక్షల",
"karent": "కరెంట్", "bassu": "బస్సు", "prayanam": "ప్రయాణం",
    # short Telugu endings written as separate words
    "lo": "లో", "ki": "కి", "ku": "కు", "ni": "ని", "nu": "ను", "tho": "తో", "ga": "గా",
}
SUFFIXES = ("lo", "ki", "ku", "ni", "tho")   # endings glued to a known word: "pathakamlo"

# Romanized Telugu words that signal "this is Telugu, not English" (no scheme names here,
# so an English question like "What is Aarogyasri?" stays English).
TELUGU_MARKERS = {
    "lo", "ki", "ku", "enta", "entha", "ela", "elaa", "emiti", "enti", "evaru", "eppudu",
    "enduku", "ekkada", "kavali", "kaavali", "cheyali", "cheyyali", "undi", "ledu", "dabbu",
    "vastundi", "vasthundi", "istaru", "arhata", "arhatha", "patralu", "pondali", "nenu",
    "naaku", "naku", "maa", "ma", "mee", "meeru", "ante", "kuda", "inka", "ippudu", "ayithe",
}

# English words that the documents also use in Latin letters - never transliterate these.
KEEP_ENGLISH = {
    "pm", "kisan", "ekyc", "kyc", "otp", "pension", "apply", "online", "status", "scheme",
    "card", "documents", "document", "amount", "eligibility", "income", "limit", "last", "date",
    "bank", "account", "mobile", "number", "go", "pmjay", "jay", "ayushman", "bharat", "gas",
    "cylinder", "bus", "free", "current", "units", "website", "portal", "form", "certificate",
    "lakh", "lakhs", "crore", "crores", "rs", "acre", "acres", "rtc", "bpl", "sc", "st", "bc",
}

# About 14,000 common English words (src/retrieve/english_words.txt). Without this list, English
# words inside romanized questions were turned into nonsense: "treatment" -> "త్రెఅత్మెంత్".
ENGLISH_WORDS_FILE = Path(__file__).with_name("english_words.txt")
ENGLISH_WORDS = {
    line.strip() for line in ENGLISH_WORDS_FILE.read_text(encoding="utf-8").splitlines()
    if line.strip() and not line.startswith("#")
}

ANUSVARA_FIX = re.compile("[నమఙఞణ]్(?=[క-హ])")   # n/m + halant before a consonant -> ం
FINAL_M = re.compile("మ్$")


def detect_query_type(query: str) -> str:
    """Return 'telugu', 'english', 'romanized_telugu' or 'code_mixed'."""
    telugu = len(TELUGU_LETTER.findall(query))
    latin = len(LATIN_LETTER.findall(query))
    if telugu and latin:
        return "code_mixed"
    if telugu:
        return "telugu"
    words = [w.lower() for w in LATIN_WORD.findall(query)]
    if any(w in TELUGU_MARKERS for w in words):
        return "romanized_telugu"
    return "english"


def word_to_telugu(word: str) -> str:
    """Transliterate one Latin word (dictionary first, then rules)."""
    lower = word.lower()
    if lower in KEEP_ENGLISH or len(lower) == 1:
        return word
    if lower in DICTIONARY:
        return DICTIONARY[lower]
    for suffix in SUFFIXES:                       # pathakamlo -> పథకం + లో
        stem = lower[: -len(suffix)]
        if lower.endswith(suffix) and stem in DICTIONARY:
            return DICTIONARY[stem] + DICTIONARY[suffix]
    if lower in ENGLISH_WORDS:                    # "age", "treatment", "hospital" stay English
        return word
    telugu = convert(lower, sanscript.OPTITRANS_DRAVIDIAN, sanscript.TELUGU)
    telugu = ANUSVARA_FIX.sub("ం", telugu)
    return FINAL_M.sub("ం", telugu)


def to_telugu_script(query: str) -> str:
    """Replace every Latin word with its Telugu-script form (punctuation and digits kept)."""
    return LATIN_WORD.sub(lambda m: word_to_telugu(m.group(0)), query)


def query_variants(query: str) -> tuple[str, list[str]]:
    """Return (query type, list of query versions to search with)."""
    query_type = detect_query_type(query)
    variants = [query]
    if query_type in ("romanized_telugu", "code_mixed"):
        telugu = to_telugu_script(query)
        if telugu != query:
            variants.append(telugu)
    return query_type, variants


def answer_language(query_type: str, question: str = "") -> str:
    """GEN-3: answer in the same form the user wrote in.
        english                                   -> "en"      English
        telugu, or code-mixed with Telugu letters -> "te"      Telugu script
        romanized Telugu (Telugu in English letters,
        e.g. "PM-KISAN lo enta dabbu vastundi?")  -> "te_latn" Telugu in English letters
    Many people type Telugu in English letters because it is easier on a phone keyboard; an
    answer in Telugu script may be harder for them to read, so they get it back the same way."""
    if query_type == "english":
        return "en"
    if query_type == "telugu" or TELUGU_LETTER.search(question):
        return "te"
    return "te_latn"


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "PM-KISAN lo enta dabbu vastundi?"
    qtype, versions = query_variants(q)
    print(f"type: {qtype}   answer language: {answer_language(qtype, q)}")
    for v in versions:
        print(f"  search with: {v}")
