"""
citations.py - check the LLM's answer against the passages it was given (after generation).

USED BY: answer.py. Tested in tests/test_generate.py.

WHAT IT DOES (SAF-2, GEN-2, GEN-5):
    0. Converts other citation styles to [n]: 【4】 ［4］ and [1, 3] -> [1][3]
    1. Splits the answer into lines and sentences
    2. Finds the [n] citation markers in each sentence; a marker is VALID only if passage n
       was actually given to the LLM
    3. Removes invalid markers; removes every sentence that has no valid citation
    4. Removes a sentence that states a number (amount, date, limit...) that does not appear
       in any passage it cites - this catches invented or mistyped figures. The comparison
       understands scanning errors, dates and lakh/crore amounts (see passage_numbers), and lets
       a sentence that corrects the question repeat the question's wrong number
       If the number is in ANOTHER passage the LLM was given, that citation is added instead
       of removing the sentence ("citation repair")
    5. Returns the cleaned answer, the list of passages actually cited, and what was removed
    If nothing grounded is left, answer.py refuses instead of showing the answer.
"""
import re
from dataclasses import dataclass, field

CITATION = re.compile(r"\[(\d{1,2})\]")
GROUPED_CITATION = re.compile(r"\[(\d{1,2}(?:\s*,\s*\d{1,2})+)\]")   # "[1, 3]" -> "[1][3]"
# Other bracket styles some models use for citations: 【4】 ［4］ 〔4〕 ⟦4⟧ -> [4]
OTHER_BRACKETS = re.compile(r"[【［〔⟦]\s*(\d{1,2})\s*[】］〕⟧]")
SENTENCE_END = re.compile(r"[.!?।]\s+|\]\s+(?=[^\s\[])")
# Words that end with a full stop but do NOT end a sentence: "Rs. 6,000", "రూ. 6,000", "G.O.Ms.No. 34"
ABBREVIATIONS = {"rs", "రూ", "no", "nos", "go", "g.o", "ms", "rt", "dt", "sri", "smt", "dr", "i.e",
                 "e.g", "etc", "vs", "st", "w.e.f", "జి.ఓ", "నెం", "తేది", "శ్రీ", "శ్రీమతి"}
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
DATE = re.compile(r"(?<![\d.])(\d{1,2})[./-](\d{1,2})[./-](\d{2,4})(?![\d])")   # 01.12.2018, 28-05-2019
HAS_WORD = re.compile(r"\w")
# A sentence that CORRECTS the user ("not Rs.10,000", "కాదు") may repeat a number from the question
# Money in the question ("Rs.20,000", "2 లక్షలు"): an answer may only repeat it to correct it.
# Other numbers the user gives about themselves ("I am 60", "5 acres") may be repeated freely.
MONEY = re.compile(r"(?:rs\.?|₹|inr|రూ\.?)\s*(\d[\d,]*(?:\.\d+)?)|(\d[\d,]*(?:\.\d+)?)\s*(?:/-|rupees|"
                   r"lakhs?|crores?|రూపాయ|లక్ష|కోట్)", re.IGNORECASE)
NEGATION = re.compile(r"(?<![A-Za-z])(?:not|no|isn't|false|incorrect|wrong|kaadu|kadu|ledu|thappu)(?![A-Za-z])"
                      r"|కాదు|లేదు|తప్పు",
                      re.IGNORECASE)
# Scanned PDFs often read a zero as the letter O: "Rs.200O/-", "2O18" -> fix only right after a digit
OCR_LETTER_O = re.compile(r"(?<=\d)[Oo]")
# ...and an 8 as the letter B: "1B years" for 18 years (stress test run 2, widow pension age)
OCR_LETTER_B = re.compile(r"(?<=\d)B(?![A-Za-z])")
# Amounts written with a unit ("10 lakhs", "పది లక్షల", "9,222 కోట్లు") also count as the full number,
# so an answer that says "Rs.10,00,000" is supported by a passage that says "Rs.10 lakhs".
TELUGU_NUMBER_WORDS = {
    "ఒక": 1, "ఒకటి": 1, "రెండు": 2, "మూడు": 3, "నాలుగు": 4, "ఐదు": 5, "ఆరు": 6, "ఏడు": 7,
    "ఎనిమిది": 8, "తొమ్మిది": 9, "పది": 10, "పన్నెండు": 12, "పదిహేను": 15, "ఇరవై": 20,
    "ముప్పై": 30, "నలభై": 40, "యాభై": 50, "అరవై": 60, "డెబ్బై": 70, "ఎనభై": 80, "తొంభై": 90, "వంద": 100,
}
UNITS = {"thousand": 1_000, "వేల": 1_000, "వేలు": 1_000, "lakh": 100_000, "lakhs": 100_000,
         "లక్ష": 100_000, "లక్షల": 100_000, "లక్షలు": 100_000, "crore": 10_000_000,
         "crores": 10_000_000, "కోటి": 10_000_000, "కోట్ల": 10_000_000, "కోట్లు": 10_000_000}
_WORDS = "|".join(sorted(TELUGU_NUMBER_WORDS, key=len, reverse=True))
_UNITS = "|".join(sorted(UNITS, key=len, reverse=True))
AMOUNT_WITH_UNIT = re.compile(rf"(\d[\d,]*(?:\.\d+)?|{_WORDS})\s*({_UNITS})", re.IGNORECASE)


# A one-word reply that opens the answer ("Yes." / "No.") has no fact of its own; it is kept
# when the sentence after it is kept (stress test: "Yes." was deleted for having no citation)
SHORT_REPLY = re.compile(r"^\W*(yes|no|avunu|kaadu|kadu|ledu|అవును|కాదు|లేదు)\W*$", re.IGNORECASE)


def passage_text(passage: dict) -> str:
    """What a citation can be checked against: title and date count too (e.g. "dated 2019")."""
    return f"{passage['title']} {passage.get('published', '')} {passage['text']}"


# Lines with no facts that make an answer read naturally: a lead-in to a list ("Here is what you
# get:") and one follow-up offer ("Would you like to know who is eligible?"). They may stand without
# a citation, but only if short and free of numbers, so no fact can hide in them.
CONNECTIVE_MAX_WORDS = 15


LIST_ITEM = re.compile(r"^\s*(?:[-*•]|\d{1,2}[.)])\s+")


def is_connective(body: str, list_follows: bool) -> bool:
    """A lead-in ending with ":" (only if a list follows it), or a follow-up question ending with
    "?"; short and with no digits in either case."""
    text = body.strip().strip("*").strip()
    if re.search(r"\d", text) or len(text.split()) > CONNECTIVE_MAX_WORDS:
        return False
    return text.endswith("?") or (text.endswith(":") and list_follows)


@dataclass
class CheckedAnswer:
    text: str                                            # answer with only grounded sentences
    cited: list[int] = field(default_factory=list)       # passage numbers used, in order
    removed: list[str] = field(default_factory=list)     # sentences dropped, with the reason
    repaired: list[str] = field(default_factory=list)    # citations added by the checker


def normalise_number(value: str) -> str:
    """'6,000' -> '6000', '2016.00' -> '2016', '05' -> '5' so numbers can be compared."""
    value = value.replace(",", "")
    value = value[:-3] if value.endswith(".00") else value
    return value.lstrip("0") or "0" if value.isdigit() else value


def numbers_in(text: str) -> set[str]:
    """Numbers with 2+ digits (amounts, years, ages, limits); single digits are list numbers.
    Dates are split into day, month and year, so "01.12.2018" and "01-12-2018" compare equal."""
    text = DATE.sub(r"\1 \2 \3", text)
    return {normalise_number(n) for n in NUMBER.findall(text) if len(normalise_number(n)) >= 2}


def passage_numbers(text: str) -> set[str]:
    """Numbers in a passage, including the other ways government documents write them:
    - the letter O read instead of zero by the scanner: "Rs.200O/-" counts as 2000,
      and B instead of 8: "1B years" also counts as 18
    - "/-" after an amount read as "1": "Rs.60001" also counts as 6000 (only for 5+ digit numbers
      ending in 1, so years like 2001 are never changed)
    - amounts with units: "10 lakhs" also gives 1000000; Telugu words "పది లక్షల" give 10 and 1000000
    - and the reverse: "10,00,000" also gives 10, "2,50,000" gives 2.5 (lakh)"""
    numbers = numbers_in(OCR_LETTER_B.sub("8", text))       # extra readings, added to the real ones
    text = OCR_LETTER_O.sub("0", text)
    numbers |= numbers_in(text)
    numbers |= {n[:-1] for n in numbers if len(n) >= 5 and n.isdigit() and n.endswith("1")}
    # "10,00,000" -> also 10 (lakh) so an answer saying "Rs.10 lakh" is supported
    for n in [int(n) for n in numbers if n.isdigit()]:
        if n >= 100_000 and n % 10_000 == 0:
            numbers.add(f"{n / 100_000:g}")
        if n >= 10_000_000 and n % 1_000_000 == 0:
            numbers.add(f"{n / 10_000_000:g}")
    # "10 lakhs" -> also 1000000; "పది లక్షల" -> also 10 and 1000000
    for value, unit in AMOUNT_WITH_UNIT.findall(text):
        number = TELUGU_NUMBER_WORDS.get(value) or float(value.replace(",", ""))
        numbers |= {f"{number:g}", str(int(number * UNITS[unit.lower()]))}
    return numbers


def is_real_sentence_end(line: str, match: re.Match) -> bool:
    """A full stop ends a sentence unless it follows an abbreviation or a number comes next."""
    if match.group(0).startswith("]"):
        return True                                  # "... [2] Next sentence" (no full stop)
    rest = line[match.end():]
    if rest[:1].isdigit():
        return False                                 # "Rs. 6,000" - the amount follows
    previous_word = re.split(r"[\s*(\[]", line[: match.start()])[-1].lower()
    return previous_word not in ABBREVIATIONS


def split_sentences(line: str) -> list[str]:
    """Split one line into sentences, without breaking after "Rs." / "రూ." / "No." etc."""
    sentences, start = [], 0
    for match in SENTENCE_END.finditer(line):
        if is_real_sentence_end(line, match):
            cut = match.start() + 1                  # keep the full stop / "]" with the sentence
            sentences.append(line[start:cut])
            start = match.end()
    sentences.append(line[start:])
    return [s.strip() for s in sentences if s.strip()]


def check_answer(answer: str, passages: list[dict], question: str = "") -> CheckedAnswer:
    """Keep only sentences with valid citations whose numbers appear in the cited passages.
    A number the user gave about themselves (age, acres) may be repeated; an AMOUNT of money from
    the question only in a sentence that corrects it ("not ...").
    If a number is missing from the cited passages but IS in another passage the LLM was given,
    that passage's citation is added (the fact is grounded, only the citation was incomplete)."""
    result = CheckedAnswer(text="")
    kept_lines = []
    answer = OTHER_BRACKETS.sub(r"[\1]", answer)
    answer = GROUPED_CITATION.sub(
        lambda m: "".join(f"[{n.strip()}]" for n in m.group(1).split(",")), answer
    )
    numbers_per_passage = [passage_numbers(passage_text(p)) for p in passages]
    money_in_question = {normalise_number(a or b) for a, b in MONEY.findall(question)}
    user_facts = numbers_in(question) - money_in_question
    lines = [line for line in answer.splitlines() if line.strip()]
    for index, line in enumerate(lines):
        list_follows = index + 1 < len(lines) and bool(LIST_ITEM.match(lines[index + 1]))
        kept_sentences, pending_reply = [], ""
        sentences = split_sentences(line)
        for position, sentence in enumerate(sentences):
            markers = [int(n) for n in CITATION.findall(sentence)]
            valid = [n for n in markers if 1 <= n <= len(passages)]
            body = CITATION.sub("", sentence).strip()
            if not HAS_WORD.search(body):
                continue                                         # only punctuation or markers
            if not valid and SHORT_REPLY.match(body):
                pending_reply = body                             # "Yes." - wait for the next one
                continue
            last_in_line = position == len(sentences) - 1
            if not valid and is_connective(body, list_follows and last_in_line):
                kept_sentences.append(sentence.strip())          # "Here is what you get:"
                continue
            if not valid:
                result.removed.append(f"no valid citation: {body}")
                continue
            supported = set().union(*(numbers_per_passage[n - 1] for n in valid))
            unsupported = numbers_in(body) - supported
            if unsupported and NEGATION.search(body):
                unsupported -= numbers_in(question)      # "It is Rs.6,000, not Rs.10,000 [1]."
            unsupported -= user_facts                    # "you are 60 years old" (from the question)
            added = []
            for number in sorted(unsupported):           # repair: cite the passage that has it
                source = next((i + 1 for i, nums in enumerate(numbers_per_passage) if number in nums),
                              None)
                if source:
                    unsupported = unsupported - {number}
                    if source not in valid + added:
                        added.append(source)
            if unsupported:
                result.removed.append(f"numbers {sorted(unsupported)} not in cited passage(s) {valid}: {body}")
                continue
            # rebuild the sentence keeping only the valid markers, in their original places
            cleaned = CITATION.sub(lambda m: m.group(0) if int(m.group(1)) in valid else "", sentence)
            cleaned = re.sub(r"\s+([.,!?])", r"\1", cleaned).strip()
            if added:
                cleaned = append_citations(cleaned, added)
                result.repaired.append(f"added {added} to: {body}")
            if pending_reply:
                cleaned, pending_reply = f"{pending_reply} {cleaned}", ""
            kept_sentences.append(cleaned)
            for n in valid + added:
                if n not in result.cited:
                    result.cited.append(n)
        if kept_sentences:
            kept_lines.append(" ".join(kept_sentences))
    # only lead-ins / follow-up questions left, no cited fact: nothing grounded to show
    result.text = "\n".join(kept_lines) if result.cited else ""
    return result


def append_citations(sentence: str, numbers: list[int]) -> str:
    """Add [n] markers at the end of a sentence, before its final full stop if it has one."""
    markers = "".join(f"[{n}]" for n in numbers)
    stripped = sentence.rstrip()
    if stripped.endswith((".", "।")):
        return stripped[:-1] + markers + stripped[-1]
    return stripped + markers
