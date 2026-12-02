"""
Unit tests for the ingestion and retrieval building blocks (NFR-7).

HOW TO RUN (from the project folder, with (.venv) active):
    python -m pytest -q

Each test checks one small, fixed example, so it runs in a second and needs no models,
no PDFs and no internet. If a test fails after you change some code, the code change
broke behaviour that used to work.
"""
from src.ingest.chunk import chunk_page, is_heading
from src.ingest.clean import clean_document, normalise_text, remove_web_menus
from src.ingest.extract import page_quality
from src.retrieve.hybrid import reciprocal_rank_fusion
from src.retrieve.text_utils import telugu_stem, tokenize
from src.retrieve.schemes import auto_scheme_filter, detect_schemes, detect_topic_schemes, expansion_variant
from src.retrieve.transliterate import answer_language, detect_query_type, to_telugu_script


# ---------- extract.py: page quality ----------
def test_empty_page_is_detected():
    assert page_quality("   \n 3 \n") == "empty"


def test_clean_telugu_page_is_ok():
    assert page_quality("తెలంగాణ ప్రభుత్వం రైతులకు పంట పెట్టుబడి సహాయాన్ని అందిస్తుంది. " * 5) == "ok"


def test_garbled_telugu_page_is_detected():
    garbled = "ర ైతు బాధ్ేత అబద్ాేలు చజప్పం తజలంగాణ ర ైతుల " * 10
    assert page_quality(garbled) == "garbled"


# ---------- clean.py ----------
def test_invisible_characters_are_removed():
    assert normalise_text("కిసాన్\u200c పథకం") == "కిసాన్ పథకం"


def test_page_numbers_removed_but_table_serial_numbers_kept():
    pages = [{"doc_id": "d", "page": 1, "text": "Title line\n1\nOld Age\n2\nWidow\n12"}]
    cleaned, removed = clean_document(pages)
    assert cleaned[0]["text"] == "Title line\n1\nOld Age\n2\nWidow"   # only the last "12" goes
    assert removed == 1


# ---------- chunk.py ----------
def test_headings():
    assert is_heading("3. Eligibility")
    assert is_heading("OPERATIONAL GUIDELINES")
    assert not is_heading("iv) All superannuated pensioners whose pension is high")
    assert not is_heading("This is a normal sentence.")


def test_chunks_respect_size_and_overlap():
    text = "\n".join(f"line {i} " + "word " * 18 for i in range(60))   # ~1200 words
    chunks, _ = chunk_page(text, target_words=350, section="")
    sizes = [len(c["text"].split()) for c in chunks]
    assert len(chunks) >= 3
    assert max(sizes) <= 350 + 20                                         # never far above target
    first_end = chunks[0]["text"].split()[-5:]
    assert " ".join(first_end) in chunks[1]["text"]                       # overlap carried over


def test_short_page_gives_one_chunk():
    chunks, _ = chunk_page("A short GO page with only a few words.", 350, "")
    assert len(chunks) == 1


# ---------- text_utils.py: tokenizer ----------
def test_telugu_stem_joins_word_forms():
    assert telugu_stem("పథకంలో") == telugu_stem("పథకం")


def test_tokenizer_numbers_and_case():
    tokens = tokenize("PM-KISAN Rs.6,000")
    assert "pm" in tokens and "kisan" in tokens and "6000" in tokens


# ---------- hybrid.py: reciprocal rank fusion ----------
def test_rrf_rewards_chunks_found_by_both_retrievers():
    a, b, c = {"chunk_id": "a"}, {"chunk_id": "b"}, {"chunk_id": "c"}
    fused = reciprocal_rank_fusion([[a, b], [b, c]])
    assert [chunk["chunk_id"] for chunk, _ in fused] == ["b", "a", "c"]
    assert abs(fused[0][1] - (1 / 62 + 1 / 61)) < 1e-9


# ---------- transliterate.py ----------
def test_query_types():
    assert detect_query_type("PM-KISAN lo enta dabbu vastundi?") == "romanized_telugu"
    assert detect_query_type("What documents do I need for Aarogyasri?") == "english"
    assert detect_query_type("రైతు భరోసా ఎకరానికి ఎంత") == "telugu"
    assert detect_query_type("apply చేయాలి ఎలా") == "code_mixed"


def test_transliteration_of_common_words():
    assert to_telugu_script("enta dabbu vastundi") == "ఎంత డబ్బు వస్తుంది"
    assert to_telugu_script("pension") == "pension"            # English words in documents are kept


def test_english_words_inside_romanized_questions_stay_english():
    # stress test 1 Dec 2026: "treatment" became "త్రెఅత్మెంత్" and "age" became "అగె"
    assert to_telugu_script("age limit entha") == "age limit ఎంత"
    assert to_telugu_script("card unte treatment free") == "card ఉంటే treatment free"
    assert to_telugu_script("enni dabbulu") == "ఎన్ని డబ్బులు"


# ---------- schemes.py ----------
def test_misspelled_and_telugu_scheme_names_are_recognised():
    assert detect_schemes("kalyan laxmi amount") == ["Kalyana Lakshmi / Shaadi Mubarak"]
    assert detect_schemes("aasra pension widow") == ["Cheyutha Pension"]
    assert detect_schemes("pmkisan installment") == ["PM-KISAN"]
    assert detect_schemes("వృద్ధాప్య పింఛను ఎంత?") == ["Cheyutha Pension"]
    assert detect_schemes("Which IPL team will win?") == []


def test_auto_filter_only_when_exactly_one_scheme_is_named():
    assert auto_scheme_filter("Gruha Jyothi free units") == "Gruha Jyothi"
    assert auto_scheme_filter("Aarogyasri vs PM-JAY coverage") is None     # two schemes
    assert auto_scheme_filter("how much money will i get?") is None        # no scheme


def test_expansion_adds_the_other_language():
    extra = expansion_variant("వృద్ధాప్య పింఛను ఎంత ఇస్తారు?")
    assert "Aasara pension" in extra and "old age" in extra


def test_topic_words_point_to_a_scheme_when_none_is_named():
    question = "My daughter is getting married next month. What help can we get?"
    assert detect_topic_schemes(question) == ["Kalyana Lakshmi / Shaadi Mubarak"]
    assert detect_topic_schemes("Which IPL team will win?") == []
    assert detect_topic_schemes("How do I apply for a passport?") == []


def test_web_page_menu_is_removed_but_pdf_tables_are_not():
    menu = ["About", "(https://a.gov.in)", "(https://b.gov.in)", "(https://c.gov.in)", "Health",
            "Camps", "Who is Who", "Contact Us", "Documents", "Tenders", "Feedback(3.0)", "Hospitals",
            "Rajiv Aarogyasri Scheme provides cover upto Rs. 10 lakhs in a year."]
    assert remove_web_menus(menu) == ["Rajiv Aarogyasri Scheme provides cover upto Rs. 10 lakhs in a year."]
    table = ["Old Age", "1000/-", "2016/-", "Widow", "1000/-", "2016/-", "Disabled", "1500/-", "3016/-"]
    assert remove_web_menus(table) == table          # no links -> not a web page -> untouched


def test_small_last_piece_of_a_page_is_merged():
    text = "\n".join(["word " * 20] * 20)              # 400 words on one page
    chunks, _ = chunk_page(text, 350, "")
    assert len(chunks) == 1                            # 50 leftover words are merged, not a new chunk


def test_answer_comes_back_in_the_form_the_user_wrote():
    assert answer_language("english", "How much is the pension?") == "en"
    assert answer_language("telugu", "పింఛను ఎంత?") == "te"
    assert answer_language("romanized_telugu", "PM-KISAN lo enta dabbu vastundi?") == "te_latn"
    assert answer_language("code_mixed", "Aasara pension ki age limit entha?") == "te_latn"
    assert answer_language("code_mixed", "వితంతువులకు pension ఎంత?") == "te"

