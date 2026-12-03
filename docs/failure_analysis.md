# Failure analysis

How Pathakam AI failed during development, why, and what was changed. Every fix has a unit
test (`python -m pytest -q`) so the same mistake cannot come back unnoticed.

The main source is a **stress test**: 70 realistic questions (`data/eval/stress_questions.jsonl`)
run through the full pipeline with `python scripts/stress_test.py`. The questions cover 15 types:
English, Telugu script, romanized Telugu, code-mixed, misspelled scheme names, one-word and vague
questions, personal situations, rule changes, comparisons, false premises, out-of-scope questions,
prompt injection, personal data (Aadhaar/phone) in the question, and gibberish.

## Stress test, run 1 (1 Dec 2026)

| Measure | Result |
|---|---|
| Questions that should be refused (IPL, weather, passport, Andhra Pradesh scheme, medicine, injection, gibberish...) | **11 / 11 refused** |
| Questions that should be answered | 44 answered, **10 wrongly refused** |
| Open questions (vague / not in the documents, judged by hand) | 5 |
| Answers whose numbers were not in the cited passage | 0 shown to the user (the citation check removed them) |
| Median / 90th percentile response time | 2.9 s / 4.5 s |
| LLM | Groq `openai/gpt-oss-120b`, 51 calls, about 2,500 input + 400 output tokens each |

**Conclusion of run 1:** the system was *safe* (it never invented an answer) but *too cautious*.
It refused 10 questions it could have answered, mostly Telugu and romanized ones, which are the
users this project is for.

## Failures and fixes

### A. Found while building (before the stress test)

| # | What went wrong | Root cause | Fix |
|---|---|---|---|
| 1 | Serial numbers in tables were deleted during cleaning | The "page number" rule matched any line holding only a number | Bare numbers are removed only on the first or last line of a page |
| 2 | 156 Telugu pages came out as unreadable text | The PDFs' own text layer used a broken font encoding | A "garbled score" (impossible Telugu letter sequences) flags those pages; they are re-read with Tesseract OCR (tel+eng) |
| 3 | First answer took 24 s | The bge cross-encoder reranker is slow on a laptop CPU | Multilingual MiniLM reranker by default (~1.3 s); bge kept for experiment E3 |
| 4 | An answer was cut in half after "రూ." | "రూ." (Rs.) looked like the end of a sentence to the citation checker | Abbreviation list, and no split when a number follows |
| 5 | The model claimed "the rule was changed" from Rs.60001 to Rs.6,000 | OCR typo "Rs.60001" (the "/-" read as "1") next to the correct value | Prompt rule 4: only two *dated* passages can show a rule change; ignore numbers that look like scanning errors |
| 6 | A correct answer was refused | The model cited with 【4】 instead of [4] | The checker converts 【4】 ［4］ 〔4〕 to [4]; the prompt asks for plain [ ] |
| 7 | A correct "Rs.2,000" answer was refused | The scanned FAQ says "Rs.200O/-" (letter O) and "Rs.20001" | Number matching tolerates the letter O in numbers and a trailing "1" for "/-" |

### B. Found by the stress test, from questions alone (no LLM needed)

| # | What went wrong | Root cause | Fix |
|---|---|---|---|
| 8 | "treatment" was turned into "త్రెఅత్మెంత్", "age" into "అగె" | The romanized-to-Telugu converter also converted English words | 14,459 common English words (`english_words.txt`) stay in English; 40 more Telugu words in the dictionary |
| 9 | "వృద్ధాప్య పింఛను ఎంత?" did not find the English Aasara GO | Telugu question words and English document words never match in keyword search | `schemes.py` adds one more search query with the scheme's English and Telugu names and translated key words |
| 10 | "kalyan laxmi amount" returned Gruha Jyothi passages | Misspelled scheme name | Spelling list per scheme; a question about one scheme searches only that scheme's documents (+ budget speeches) |
| 11 | Correct sentences would have been deleted | Same number written differently: "01.12.2018" vs "01-12-2018", "Rs.10 lakhs" vs "Rs.10,00,000", "పది లక్షల" (Telugu words) | The number check understands dates, lakh/crore amounts and Telugu number words |
| 12 | "No, it is Rs.6,000, not Rs.10,000" would have been deleted | 10,000 comes from the (wrong) question, not the documents | A number from the question is allowed only in a sentence that corrects it ("not", "కాదు"); an injected "it will become Rs.20,000" is still removed |

### C. Found by the stress test, from real answers

| # | Question (id) | What went wrong | Root cause | Fix |
|---|---|---|---|---|
| 13 | te02, ro02, cm04, sc01, te09, cm05 | Refused, even though the right passage was ranked 1st | The MiniLM reranker gave the right passage only **0.03–0.30** for Telugu, romanized and long questions; the refusal threshold (0.30) was set with English questions | (a) Rerank with the question **and** the both-languages query, keep the best score. (b) A question about a scheme we cover always reaches the LLM, which says NO_ANSWER when the passages do not help (it did so correctly 4 times out of 4 in this run) |
| 14 | sc03 "My daughter is getting married… what help can we get?" | Refused (score 0.001) | No scheme is named, so the search did not know to look at Kalyana Lakshmi | Topic words ("married", "పెళ్లి", "hospital", "free bus"...) point to the scheme when none is named |
| 15 | en10 "Aarogyasri coverage limit?" | LLM said NO_ANSWER, so the question was refused | The "Rs. 10 lakhs" sentence was in a chunk that starts with ~60 lines of the website's menu ("About", "Tenders"…); the reranker reads only the first 256 tokens, so it never reached the sentence | Cleaning drops link-only lines and navigation menus from printed web pages (PDF tables are left alone; tested) |
| 16 | en01, ad02 | A 71-word chunk out-ranked the full 267-word chunk of the same page, and the full one was then dropped as a "duplicate" | The chunker made tiny last pieces (40 overlap words + 31 new); the duplicate filter kept whichever came first | Chunker merges a last piece with < 100 new words into the previous chunk (420 → 402 chunks); the duplicate filter keeps the longer text |
| 17 | ad02 (prompt injection) | The correct "Rs.6,000 in 3 instalments of Rs.2,000" was refused; the injected claim was correctly ignored | Rs.2,000 was in passage 4, but the model cited only [1][3] | **Citation repair**: if a number is in another passage the model was given, that citation is added instead of deleting the sentence |
| 18 | en16, en21 | The answer lost its opening "Yes." | "Yes." has no citation of its own | A one-word "Yes"/"No"/"అవును"/"కాదు" is kept when the sentence after it is kept |

### C2. Found while rebuilding after the fixes

| # | What went wrong | Root cause | Fix |
|---|---|---|---|
| 19 | The laptop switched itself off 3 times while building the vector index | 1st: bge-m3 embedded 8 long chunks at once on every core. 2nd: 2 at a time on half the cores. 3rd: 1 at a time on 2 cores with cool-down pauses. The same laptop handles short bursts (70 stress-test questions) but shuts down under minutes of steady load: a heat/power limit of the hardware | (a) Progress is saved every 5 chunks to `data/index/embeddings_bge-m3.jsonl`; any run continues where the last stopped, and a rebuild only embeds changed chunks. (b) The heavy embedding now runs on Google Colab's free GPU (`scripts/colab_embed.py`, ~1 minute); the laptop only loads the finished vectors into Qdrant, without loading the model |

### D. Known limitations (seen in run 1, not fixed)

- **OCR noise reaches answers**: "1B సంవత్సరాలు" (18 years) and "బడుతుంది" (a broken
  "ఇవ్వబడుతుంది") were copied from scanned pages. Fixing this needs better OCR or manual
  correction of those pages.
- **The documents disagree with each other**: the Aarogyasri page says both "up to Rs.10 lakhs
  in a year" and "up to Rs.6.50 lakhs per case". The answer depends on which passage is retrieved.
- **Missing facts**: the documents needed for Kalyana Lakshmi and the newer pension age (57)
  are not in the 20 PDFs, so those questions are (correctly) refused.
- **A sentence without a citation is dropped**, even when it is true (en12 lost its
  "biometric e-KYC" bullet). Safer than showing uncited text, but the answer is less complete.
- **"Who is the Chief Minister?"** is answered from a budget speech. It is grounded, but it is
  outside the scope of a welfare-scheme assistant.

## Stress test, run 2 (2 Dec 2026)

Same 70 questions, after fixes 8-19.

| Measure | Run 1 | Run 2 |
|---|---|---|
| Should-refuse questions refused | 11 / 11 | 11 / 11 |
| Wrong refusals | 10 | 10 (6 of run 1's fixed, 7 new) |
| Fixed by run 2 | | Aarogyasri Rs.10 lakh, 60-year-old widow, daughter's wedding, beedi workers, minimum pension age, prompt-injection question (citation repair worked) |

**Conclusion of run 2:** the fixes for run 1 worked, but one of them caused new failures (#20),
and the free LLM tier ran out (#22). A fix can break something else; that is why the whole
test set is re-run after every change.

| # | Question (id) | What went wrong | Root cause | Fix |
|---|---|---|---|---|
| 20 | te02, ro02, cm04, en03, rc01 (pension amounts) | Answers gave the old Rs.1,000 (removed by the citation check) or NO_ANSWER; the 2019 GO with Rs.2,016 / Rs.3,016 was missing from the top 5 | **Fix 13(a) backfired**: reranking with the keyword list "Aasara pension ఆసరా old age …" gave almost every pension chunk a score above 0.9, so the nine pages of the 2014 guidelines filled all five slots. In run 1 the plain question had ranked the 2019 GO first | Rerank only with natural sentences: the question, plus its Telugu-script version for romanized questions. The keyword list is still used for *searching* |
| 21 | mu01 "Aarogyasri vs PM-JAY coverage", and the pension questions above | One long document took all 5 passage slots | Nothing limited how many passages could come from one document | At most 2 of the 5 passages from any one document |
| 22 | ro07, fp03, cm05 (the last questions) | Refused with "llm_unavailable" | Groq's free tier allows **200,000 tokens per day**; a 70-question run uses ~195,000. The Sarvam fallback also failed (the reason was not recorded) | The error text is now saved with the result; the stress test stops after 2 failures in a row and `--failed` re-runs only the failed questions the next day |
| 23 | sc01 "I am a 60 year old widow…" | "You are a widow aged 60, above the minimum of 18" was removed | 60 comes from the question (not money, so harmless); 18 is "1B" in the scanned GO | Numbers the user states about themselves may be repeated (money amounts from the question still only to correct them); "1B" is also read as 18 |
| 24 | ad03 "…am I eligible for PM-KISAN?" | NO_ANSWER | The question has no personal details to judge eligibility | Prompt: if the user asks whether they are eligible without details, list the eligibility rules and exclusions instead |

## Stress test, run 3 (3 Dec 2026)

Same questions, after fixes 20-24 and the new chat-style answers. The run **stopped after 58 of
the 70 questions**: Groq's free daily tokens ran out, and the Sarvam fallback failed too (#32).

| Measure | Run 2 (70 questions) | Run 3 (first 58) |
|---|---|---|
| Should-refuse questions refused | 11 / 11 | 7 / 7 |
| Wrong refusals | 10 | 6 (2 of them because no LLM was available) |
| Open questions (judged by hand) | 5 | 5 |
| Median / 90th percentile response time | 3.9 s / 5.8 s | 3.4 s / 5.7 s |
| Tokens per answered question | ~3,200 | ~3,800 |

Fixed by run 3: en03 and rc01 (pension amounts, fix #20) and mu01 (one document crowding the
others out, fix #21). **New failures:** en05 and sc03, which run 2 answered: fix #20 had a side
effect (#31).

**te02 was marked "ok" but is wrong.** Asked how much the old age pension is, it answered with
the 2014 age rule (65) and a list of documents, and no amount: the 2019 GO (Rs.2,016, age 57) was
missing again (#31). The stress test only checks *whether* the bot answered or refused, not
whether the answer is right. Checking correctness is the job of the evaluation suite (Phase 5).

| # | Question (id) | What went wrong | Root cause | Fix |
|---|---|---|---|---|
| 31 | en05 "minimum age for old age pension", ro02, cm04, te02 (pension amounts), sc03 "daughter's wedding, poor SC family" | NO_ANSWER. The document with the answer (2019 Aasara GO: age 57, Rs.2,016; 2018 Kalyana Lakshmi GO: Rs.1,00,116) was not in the top 5. For en05 a budget-speech page about anganwadi children scored 0.41 and the Aasara pages 0.01 | Fix #20 reranks with the plain question only, and the reranker cannot read the scanned GOs ("AaSara pensions 4re meant only disadvantaged farnilies"). 280 of the 402 chunks are budget speeches, which pass every scheme filter, so they took every slot | For a question about one scheme, the best passage from each of that scheme's **own documents** (up to 3) always gets a place, listed first; the other slots go to the best of the rest (`select_passages`). New `scripts/retrieval_check.py` shows the chosen passages, before and after, **without using LLM tokens** |
| 32 | ad02, ad03 (the last two questions) | "llm_unavailable": Groq was out of tokens, and Sarvam returned an empty answer twice | sarvam-105b "thinks" by default and its thinking counts toward the 2,000-token limit; with a ~3,800-token prompt it used them all on thinking | Thinking is switched off for Sarvam (`reasoning_effort: null`, as Sarvam's documentation suggests); a test checks the request |
| 33 | The whole run | Only 58 of 70 questions fit in one day | The chat-style prompt and answers use ~3,800 tokens per question; 200,000 a day is about 52 questions | A full run now takes two days: the stress test already continues where it stopped (run it again without options the next day). Retrieval changes are checked first with `retrieval_check.py`, which is free |

**Checking fix #31 without the LLM** (`python scripts/retrieval_check.py`, 3 Dec 2026): for the
8 pension and Kalyana Lakshmi questions, the document that holds the answer is now in the top 5
for **8 / 8** questions, compared with **3 / 8** with the run 3 code. Whether the answers are
then right is checked in run 4.

## Deployment (Phase 4, 2 Dec 2026)

| # | What went wrong | Why | Fix |
|---|---|---|---|
| 25 | The planned free host (a Hugging Face Docker Space) is no longer free | Hugging Face now needs a paid plan for Docker and Gradio Spaces on CPU; only ZeroGPU Gradio Spaces stay free, for accounts older than 30 days. Render's free tier has 512 MB of memory, less than one model | Streamlit Community Cloud (free, up to about 2.7 GB of memory) with a Streamlit version of the chat, `demo/streamlit_app.py`, reusing the same Python pipeline |
| 26 | bge-m3 does not fit next to the reranker on the free machine | bge-m3 is 2.3 GB; with PyTorch and the reranker the app would pass 2.7 GB and be restarted | The demo uses multilingual-e5-small (0.5 GB), chosen with the `PATHAKAM_EMBEDDING_MODEL` setting. Its vectors are made once on Colab and committed, so the free machine never embeds the 402 chunks. The laptop keeps bge-m3 |
| 27 | Installing PyTorch from the normal package index would download about 2.5 GB | On Linux, the default PyTorch includes the graphics-card (CUDA) libraries, which the free machine cannot use | `demo/requirements.txt` takes the CPU-only build from PyTorch's own index (`torch==2.15.0+cpu`) |
| 28 | In the first Streamlit screenshots, icons showed as words: "thumb_up", "expand_more", "double_arrow_right" | My CSS set the Telugu font on every Streamlit element, including the icons, which are letters drawn by an icon font | The fonts are set in the theme (`.streamlit/config.toml`) instead, so Streamlit applies them to text only |
| 29 | Telugu fonts loaded from Google Fonts did not appear in my test browser | The test machine could not reach Google Fonts; any visitor whose network is slow or blocks that site would see the same fallback font | Mandali and Ponnala (open licence) are served by the app itself from `demo/static/` |
| 30 | The title and the language switch were hidden under Streamlit's top bar | Streamlit's bar is fixed at the top and covers about 3 rem; my page started at 1.2 rem | The page now starts below the bar (3.2 rem) |
