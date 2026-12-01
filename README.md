# Pathakam AI

A Telugu–English question-answering assistant for government welfare schemes available to people in Telangana — Telangana state schemes and central government schemes — built with Retrieval-Augmented Generation (RAG).

Ask a question in Telugu, English, a mix of both, or Telugu typed in English letters. Pathakam AI finds the answer in official scheme documents, replies in your language, and cites the document and page behind every fact. If the documents don't contain the answer, it says so instead of guessing.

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

| Date        | Decision                                                                                           | Reason                                                                                                                                             |
| ----------- | -------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------- | --- |
| 30 Nov 2026 | Scope narrowed from Telangana + Andhra Pradesh + central to **Telangana + central schemes**        | The two states have similarly named schemes with different rules (e.g. "Rythu Bharosa"). Mixing them risks answering with the wrong state's rules. |
| 1 Dec 2026  | Dropped TS ePASS scholarships; 9 schemes instead of 10                                             | No official scheme document found, only the application portal                                                                                     |
| 1 Dec 2026  | Mahalakshmi kept, covered only by budget speeches                                                  | Official GO PDFs for Mahalakshmi could not be downloaded; known limitation                                                                         |
| 1 Dec 2026  | Chunks never cross a page boundary (target 350 words, 40-word overlap); median chunk is ~140 words | Every chunk cites exactly one page (UC-7); many GO and OCR pages hold under 200 words   
| 1 Dec 2026 | Default reranker: mmarco-mMiniLMv2 (256 tokens) instead of bge-reranker-v2-m3 | On a laptop CPU, bge-reranker took ~24 s for 20 candidates vs ~4 s for MiniLM; the response-time target (G7) rules bge out. bge kept as an option for experiment E3 |                                                           |     |

## AI tools

See [docs/ai_tools_log.md](docs/ai_tools_log.md) for how AI assistants were used and where I corrected or overrode them.

> This project is not official advice. Always confirm with the official government source.
