# Pathakam AI

A Telugu–English question-answering assistant for government welfare schemes available to people in Telangana — Telangana state schemes and central government schemes — built with Retrieval-Augmented Generation (RAG).

Ask a question in Telugu, English, a mix of both, or Telugu typed in English letters. Pathakam AI finds the answer in official scheme documents, replies in your language, and cites the document and page behind every fact. If the documents don't contain the answer, it says so instead of guessing.

**Try it live: [pathakam-ai.streamlit.app](https://pathakam-ai.streamlit.app/?lang=en)** (free hosting:
if nobody has used it for a while, it takes a minute or two to wake up).

## Status

🚧 Work in progress — the project is being built step by step.

## Schemes covered (planned)

**Central government (as they apply in Telangana)**

- PM-KISAN
- Ayushman Bharat PM-JAY

**Telangana**

- Rythu Bharosa (replaced Rythu Bandhu)
- Cheyutha pension (formerly Aasara)
- Aarogyasri
- Kalyana Lakshmi / Shaadi Mubarak
- Indiramma Indlu
- Gruha Jyothi
- Mahalakshmi

## Planned features

- Answers questions from official scheme documents only
- Understands Telugu script, English, code-mixed and romanized Telugu questions
- Cites the document and page for every fact
- Refuses to answer when the documents don't support an answer
- Web app built with React and FastAPI

## Decisions

| Date | Decision | Reason |
| --- | --- | --- |
| 30 Nov 2026 | Scope narrowed from Telangana + Andhra Pradesh + central to **Telangana + central schemes** | The two states have similarly named schemes with different rules (e.g. "Rythu Bharosa"). Mixing them risks answering with the wrong state's rules. |
| 1 Dec 2026 | Dropped TS ePASS scholarships; 9 schemes instead of 10 | No official scheme document found, only the application portal |
| 1 Dec 2026 | Mahalakshmi kept, covered only by budget speeches | Official GO PDFs for Mahalakshmi could not be downloaded; known limitation |
| 1 Dec 2026 | Chunks never cross a page boundary (target 350 words, 40-word overlap); median chunk is ~140 words | Every chunk cites exactly one page (UC-7); many GO and OCR pages hold under 200 words |
| 1 Dec 2026 | Default reranker: mmarco-mMiniLMv2 (256 tokens) instead of bge-reranker-v2-m3 | On a laptop CPU, bge-reranker took ~24 s for 20 candidates vs ~4 s for MiniLM; the response-time target (G7) rules bge out. bge kept as an option for experiment E3 |
| 1 Dec 2026 | LLM: Groq free tier (`openai/gpt-oss-120b`), Sarvam free credits (`sarvam-105b`) as fallback | Free APIs only; Groq answered all 51 stress-test calls in ~1-2 s |
| 1 Dec 2026 | A question about a scheme we cover always reaches the LLM; the 0.30 reranker threshold applies only to other questions | The MiniLM reranker scored the right passage 0.03-0.30 for Telugu/romanized questions (7 wrong refusals in the stress test); the LLM's NO_ANSWER is the second safety gate |
| 1 Dec 2026 | Scheme names, spellings and topic words are recognised (`schemes.py`) and used for an automatic scheme filter and a both-languages search query | Telugu questions could not find English GOs by keyword; misspellings ("kalyan laxmi") found the wrong scheme |
| 1 Dec 2026 | Citation check adds a missing citation when the number is in another given passage, instead of deleting the sentence | A correct answer was refused only because the model cited 2 of the 3 passages it used |
| 2 Dec 2026 | Interface language is a Telugu / English toggle for the whole site; the "answer in" option was removed and every answer comes back in the language and script of the question (Telugu script, Telugu in English letters, or English) | Showing every label in both languages was cluttered; people read the interface in the language they are comfortable in but ask questions however they type. Replaces the answer-language toggle of UI-3 |
| 2 Dec 2026 | Multi-turn chat: the website sends the last 3 exchanges; a small model (Groq openai/gpt-oss-20b, its own free allowance) rewrites a follow-up into a standalone question for search; the bot asks for missing personal details before judging eligibility | Follow-ups like "evaru arhulu?" have no scheme name, so search found nothing; a standalone question ("Who is eligible for PM-KISAN?") finds the right pages. If the small model fails, the previous question is joined to the new one |
| 2 Dec 2026 | Free public demo on Streamlit Community Cloud (demo/streamlit_app.py), using the same Python pipeline, with multilingual-e5-small instead of bge-m3; its vectors are made once on Colab and committed with chunks.jsonl | Hugging Face Docker and Gradio Spaces now need a paid plan and Render's free 512 MB cannot hold the models. Streamlit's free machine (up to about 2.7 GB) fits e5-small (0.5 GB) and the reranker, but not bge-m3 (2.3 GB) |
| 3 Dec 2026 | For a question about one scheme, the best passage from each of the scheme's own documents (up to 3) is always given to the LLM, before the best of the rest | Stress test run 3: the reranker cannot read the scanned GOs, and 280 of the 402 chunks are budget speeches, which matched every scheme; they took all 5 slots and the 2019 pension GO was lost (failure #31) |
| 3 Dec 2026 | Thinking switched off for the Sarvam fallback | sarvam-105b spent its whole token limit thinking and returned empty answers, so the fallback failed exactly when Groq ran out (failure #32) |

See [docs/failure_analysis.md](docs/failure_analysis.md) for every failure found and how it was fixed.

## Free online demo

The chat also runs as a Streamlit app, hosted for free on Streamlit Community Cloud at
https://pathakam-ai.streamlit.app (see "Decisions" for why it uses the smaller e5-small search
model there). Each visitor can ask 5 questions a minute and 40 a day, and the app answers at most
300 a day, which keeps it inside the free LLM allowance.

Run it on your laptop (from the project folder, with `.venv` active):

```
pip install streamlit
python -m src.retrieve.dense --build --model e5-small
streamlit run demo/streamlit_app.py
```

To deploy: Python 3.11, main file `demo/streamlit_app.py`, and `GROQ_API_KEY` and `SARVAM_API_KEY`
in the app's Secrets. The packages it installs are in `demo/requirements.txt`. The fonts in
`demo/static/` are Mandali and Ponnala (SIL Open Font License).

## AI tools

See [docs/ai_tools_log.md](docs/ai_tools_log.md) for how AI assistants were used and where I corrected or overrode them.

> This project is not official advice. Always confirm with the official government source.
