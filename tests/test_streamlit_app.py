"""
test_streamlit_app.py - the Streamlit demo, driven like a visitor would, with a fake answerer
(no models, no LLM, no API keys). Skipped if Streamlit is not installed.

RUN:  python -m pytest tests/test_streamlit_app.py -q
"""
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = str(Path(__file__).resolve().parent.parent / "demo" / "streamlit_app.py")


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("PATHAKAM_FAKE_ANSWERER", "1")
    monkeypatch.setenv("PATHAKAM_DB", str(tmp_path / "log.db"))
    at = AppTest.from_file(APP, default_timeout=30)
    at.run()
    assert not at.exception
    return at


def all_text(at) -> str:
    return " ".join(m.value for m in at.markdown) + " " + " ".join(c.value for c in at.caption)


def test_opens_in_telugu_with_welcome(app):
    assert "నమస్కారం" in all_text(app)
    assert app.chat_input[0].placeholder == "పథకాల గురించి ఏదైనా అడగండి"


def test_language_toggle_switches_everything(app):
    app.segmented_control[0].set_value("en").run()
    assert "Namaskaram" in all_text(app)
    assert app.chat_input[0].placeholder == "Ask anything about these schemes"


def test_question_gets_answer_with_citations_and_followups(app):
    app.chat_input[0].set_value("How much does PM-KISAN give?").run()
    assert not app.exception
    text = all_text(app)
    assert '<span class="bottu">1</span>' in text              # citations shown as bottu
    assert "Rs.6,000 a year" in text
    labels = [b.label for b in app.button]
    assert "ఎవరు అర్హులు?" in labels                         # follow-ups under the last answer
    assert len(app.session_state.messages) == 2


def test_follow_up_sends_history_and_shows_understood_as(app):
    app.chat_input[0].set_value("How much does PM-KISAN give?").run()
    follow = next(b for b in app.button if b.label == "ఎవరు అర్హులు?")
    follow.click().run()
    assert not app.exception
    assert len(app.session_state.messages) == 4
    assert any("Who is eligible for PM-KISAN?" in c.value for c in app.caption)


def test_example_button_asks_directly(app):
    app.button(key="ex_0").click().run()
    assert app.session_state.messages[0]["content"] == "వృద్ధాప్య పింఛను ఎంత ఇస్తారు?"


def test_busy_llm_shows_friendly_error_and_retry(app):
    app.chat_input[0].set_value("please error").run()
    assert "జవాబులిచ్చే సేవ ఇప్పుడు బిజీగా ఉంది" in " ".join(w.value for w in app.warning)
    app.button(key="retry_1").click().run()
    assert len(app.session_state.messages) == 2                 # the failed pair was replaced


def test_new_chat_clears(app):
    app.chat_input[0].set_value("How much does PM-KISAN give?").run()
    app.sidebar.button[0].click().run()
    assert app.session_state.messages == []


def test_answer_text_cannot_inject_html():
    # to_markdown is a plain function: test it without starting the page
    source = open(APP, encoding="utf-8").read()
    namespace = {}
    start = source.index("CITATION = re.compile")
    end = source.index("def tidy_partial")
    exec("import html, re\n" + source[start:end], namespace)
    out = namespace["to_markdown"]("<script>x</script> costs $5 [1] [9]", [{"n": 1}])
    assert "<script>" not in out and "&lt;script&gt;" in out
    assert "\\$5" in out
    assert '<span class="bottu">1</span>' in out and "9" not in out
