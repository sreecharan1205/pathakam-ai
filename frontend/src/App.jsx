// App.jsx - Pathakam as a chat assistant.
//
//   header:   the పథకం wordmark, a "Schemes" button (opens the list of schemes), language switch
//   chat:     the assistant's welcome message (what it answers, the schemes, example questions,
//             how it works), then the conversation: your questions on the right, answers on the
//             left, appearing word by word, each with its sources, Copy and feedback buttons.
//             It is a real conversation: the last turns are sent with every question, so
//             follow-ups ("who is eligible?") and answers to the bot's own questions ("62") are
//             understood. Under the latest answer, suggested follow-ups; "+" starts a new chat.
//   composer: the question box, always at the bottom
//
// LANGUAGE: the switch changes the whole interface (texts in i18n.js). Questions can be asked in
// any language; each answer comes back in the language and script of its question.
//
// Requirements covered: UI-1 (one question box + example questions), UI-2 (clickable citations,
// SourceSlip.jsx), UI-3 (Telugu / English), UI-4 (scheme list; the backend also detects the
// scheme by itself), UI-5 (feedback), UI-6 (thinking indicator, friendly errors), UI-7 (phone
// first), UI-8 (the "how do I answer" part of the welcome message).
import { useCallback, useEffect, useRef, useState } from "react";
import { askQuestion, sendFeedback } from "./api.js";
import AnswerText, { tidyPartial } from "./AnswerText.jsx";
import { TEXT, UI_LANGUAGES, errorText, saveLanguage, savedLanguage } from "./i18n.js";
import Muggu from "./Muggu.jsx";
import { SCHEMES } from "./schemes.js";
import SourceSlip from "./SourceSlip.jsx";

const MAX_CHARS = 500;

/* ---------------- small pieces ---------------- */

function LanguageToggle({ language, onChange, label }) {
  return (
    <div className="lang-toggle" role="group" aria-label={label}>
      {UI_LANGUAGES.map((l) => (
        <button key={l.code} type="button" lang={l.code} aria-pressed={language === l.code}
                onClick={() => onChange(l.code)}>
          {l.label}
        </button>
      ))}
    </div>
  );
}

function Avatar() {
  // a tiny muggu: four petals around a kumkum dot
  return (
    <span className="avatar" aria-hidden="true">
      <svg viewBox="-12 -12 24 24">
        <circle r="7.5" className="avatar-ring" />
        {[45, 135, 225, 315].map((a) => (
          <ellipse key={a} rx="2.2" ry="5" transform={`rotate(${a}) translate(0 -5)`} className="avatar-petal" />
        ))}
        <circle r="2.2" className="avatar-dot" />
      </svg>
    </span>
  );
}

function ThinkingDots({ label }) {
  return (
    <div className="thinking" role="status">
      <span className="thinking-dots" aria-hidden="true">
        {Array.from({ length: 9 }, (_, i) => <span key={i} style={{ "--i": i }} />)}
      </span>
      <span>{label}</span>
    </div>
  );
}

const Icon = {
  send: <path d="M4 12 L20 4 L14 20 L11.5 13 Z" />,
  copy: <><rect x="8" y="8" width="11" height="12" rx="2.5" /><path d="M5 15V6.5A2.5 2.5 0 0 1 7.5 4H15" /></>,
  up: <path d="M7 11v8H4v-8h3Zm0 0 4-7c1.4 0 2.3 1 2 2.4L12.4 10H18a2 2 0 0 1 2 2.3l-1.1 5.4A2 2 0 0 1 17 19H7" />,
  down: <path d="M7 13V5H4v8h3Zm0 0 4 7c1.4 0 2.3-1 2-2.4l-.6-3.6H18a2 2 0 0 0 2-2.3l-1.1-5.4A2 2 0 0 0 17 5H7" />,
  chevron: <path d="M6 9l6 6 6-6" />,
  plus: <path d="M12 5v14M5 12h14" />,
  list: <><path d="M9 6h11M9 12h11M9 18h11" /><circle cx="4.5" cy="6" r="1" /><circle cx="4.5" cy="12" r="1" /><circle cx="4.5" cy="18" r="1" /></>,
};
function Svg({ name }) {
  return <svg viewBox="0 0 24 24" className="icon" aria-hidden="true">{Icon[name]}</svg>;
}

/* ---------------- the answer appearing word by word ---------------- */

function useReveal(text) {
  // like a chat assistant typing: shows the answer in about 1.5 seconds, at most
  const reduced = typeof window !== "undefined" &&
    window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  const [shown, setShown] = useState(reduced ? text.length : 0);
  useEffect(() => {
    if (reduced) return undefined;
    const words = text.split(/(\s+)/);
    const step = Math.max(1, Math.ceil(words.length / 70));
    let count = 0;
    const timer = setInterval(() => {
      count += step;
      setShown(words.slice(0, count).join("").length);
      if (count >= words.length) clearInterval(timer);
    }, 22);
    return () => clearInterval(timer);
  }, [text, reduced]);
  return { visible: tidyPartial(text.slice(0, shown)), done: shown >= text.length };
}

function plainText(result, t) {
  // what "Copy" puts on the clipboard: the answer without markers, then the sources
  const answer = result.answer.replace(/\s*\[\d{1,2}\]/g, "").replace(/\*\*/g, "");
  const sources = result.citations.map((c) => `[${c.n}] ${c.doc_title}, ${t.page(c.page)}`).join("\n");
  return sources ? `${answer}\n\n${t.sources}:\n${sources}` : answer;
}

function BotAnswer({ result, question, t, onCite, onSettled, followUps, onFollowUp }) {
  const { visible, done } = useReveal(result.answer);
  const [copied, setCopied] = useState(false);
  const [rating, setRating] = useState(null); // null | "up" | "down" | "saving"

  useEffect(() => { onSettled(); }, [visible, onSettled]); // follow the newest words

  const rate = async (value) => {
    setRating("saving");
    try {
      await sendFeedback(result.request_id, value);
      setRating(value);
    } catch {
      setRating(null);
    }
  };
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(plainText(result, t));
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // clipboard blocked: nothing to do
    }
  };

  const understood = result.standalone_question && result.standalone_question !== question;
  return (
    <>
      {understood && (
        <p className="understood"><span>{t.understoodAs}</span> {result.standalone_question}</p>
      )}
      <div lang={result.answer_language === "te" ? "te" : "en"}
           className={result.refused ? "answer-refused" : undefined}>
        <AnswerText text={visible} citations={result.citations} onCite={onCite} t={t} />
      </div>

      {done && result.citations.length > 0 && (
        <div className="sources">
          <span className="sources-label">{t.sources}</span>
          {result.citations.map((c) => (
            <button key={c.n} type="button" className="source-chip" onClick={() => onCite(c)}>
              <span className="bottu" aria-hidden="true">{c.n}</span>
              <span className="source-chip-title" lang="en">{c.doc_title}</span>
              <span className="source-chip-page">{t.page(c.page)}</span>
            </button>
          ))}
        </div>
      )}

      {done && (
        <div className="actions">
          <button type="button" className="action" onClick={copy}>
            <Svg name="copy" /> {copied ? t.copied : t.copy}
          </button>
          {rating === "up" || rating === "down" ? (
            <span className="action-note">{t.thanks}</span>
          ) : (
            <>
              <button type="button" className="action action-icon" onClick={() => rate("up")}
                      disabled={rating === "saving"} aria-label={t.helpful} title={t.helpful}>
                <Svg name="up" />
              </button>
              <button type="button" className="action action-icon" onClick={() => rate("down")}
                      disabled={rating === "saving"} aria-label={t.notHelpful} title={t.notHelpful}>
                <Svg name="down" />
              </button>
            </>
          )}
        </div>
      )}

      {done && followUps && (
        <div className="chips follow-ups">
          {t.followUps.map((f) => (
            <button key={f.label} type="button" className="chip chip-follow" onClick={() => onFollowUp(f.send)}>
              {f.label}
            </button>
          ))}
        </div>
      )}
    </>
  );
}

function BotMessage({ children, className = "" }) {
  return (
    <div className={`msg msg-bot ${className}`}>
      <Avatar />
      <div className="bubble bubble-bot">{children}</div>
    </div>
  );
}

/* ---------------- the welcome message ---------------- */

function Welcome({ t, language, onExample, onScheme }) {
  return (
    <BotMessage className="msg-welcome">
      <Muggu className="welcome-muggu" />
      <p className="welcome-hello">{t.welcome[0]}</p>
      {t.welcome.slice(1).map((p) => <p key={p}>{p}</p>)}

      <p className="welcome-label">{t.schemesIKnow}</p>
      <div className="chips">
        {SCHEMES.map((s) => (
          <button key={s.en} type="button" className="chip chip-scheme" onClick={() => onScheme(s)}>
            {language === "te" ? s.te : s.en}
          </button>
        ))}
      </div>

      <p className="welcome-label">{t.tryAsking}</p>
      <div className="chips">
        {t.examples.map((ex) => (
          <button key={ex} type="button" className="chip chip-example" onClick={() => onExample(ex)}>
            {ex}
          </button>
        ))}
      </div>

      <details className="how">
        <summary>{t.howTitle}</summary>
        {t.how.map((p) => <p key={p}>{p}</p>)}
        <p className="credit">
          {t.madeBy}{" "}
          <a href="https://github.com/sreecharan1205/pathakam-ai" target="_blank" rel="noreferrer">{t.sourceCode}</a>
        </p>
      </details>
    </BotMessage>
  );
}

/* ---------------- the list of schemes (header button) ---------------- */

function SchemesPanel({ t, language, onPick, onClose }) {
  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <>
      <div className="panel-backdrop" onClick={onClose} aria-hidden="true" />
      <section className="schemes-panel" aria-label={t.schemesTitle}>
        <div className="schemes-panel-head">
          <h2>{t.schemesTitle}</h2>
          <button type="button" className="panel-close" onClick={onClose}>{t.close}</button>
        </div>
        <div className="thoranam" aria-hidden="true" />
        <ul>
          {SCHEMES.map((s) => (
            <li key={s.en} className="scheme">
              <p className="scheme-name">{language === "te" ? s.te : s.en}</p>
              <p className="scheme-line">{language === "te" ? s.teLine : s.enLine}</p>
              <div className="scheme-foot">
                <button type="button" className="scheme-ask" onClick={() => onPick(s)}>{t.askAbout}</button>
                <span className="scheme-level">{t.level[s.level]}</span>
              </div>
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}

/* ---------------- the page ---------------- */

export default function App() {
  const [language, setLanguage] = useState(savedLanguage); // interface language: "te" | "en"
  const [messages, setMessages] = useState([]);            // oldest first
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [showSchemes, setShowSchemes] = useState(false);
  const [openCitation, setOpenCitation] = useState(null);
  const [conversationId, setConversationId] = useState(() => crypto.randomUUID());
  const box = useRef(null);
  const end = useRef(null);
  const t = TEXT[language];

  useEffect(() => {
    document.documentElement.lang = language; // correct fonts and screen-reader voice
    saveLanguage(language);
  }, [language]);

  // new message: scroll down. While an answer is appearing: follow it only if the person has not
  // scrolled up to read something else.
  const scrollToEnd = useCallback((force = false) => {
    const nearBottom = window.innerHeight + window.scrollY >= document.body.scrollHeight - 160;
    if (force || nearBottom) end.current?.scrollIntoView({ block: "end" });
  }, []);
  useEffect(() => { if (messages.length) scrollToEnd(true); }, [messages.length, scrollToEnd]);
  const closeSlip = useCallback(() => setOpenCitation(null), []);
  const closeSchemes = useCallback(() => setShowSchemes(false), []);

  // the question box grows with its text, up to about six lines
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    el.style.height = "auto";
    if (draft) el.style.height = `${Math.min(el.scrollHeight, 168)}px`; // empty: back to one line
  }, [draft]);

  // the earlier turns of this chat (finished answers only), sent so follow-ups are understood;
  // the server keeps the last 3 exchanges
  function conversationSoFar() {
    const history = [];
    messages.forEach((m, i) => {
      if (m.role !== "bot" || m.status !== "done") return;
      const asked = messages[i - 1];
      if (asked?.role === "user") history.push({ role: "user", content: asked.text });
      history.push({ role: "assistant", content: m.result.answer, language: m.result.answer_language });
    });
    return history.slice(-6);
  }

  function newChat() {
    setMessages([]);
    setConversationId(crypto.randomUUID());
    setDraft("");
    window.scrollTo({ top: 0 });
  }

  async function send(text) {
    const question = text.trim();
    if (!question || question.length > MAX_CHARS || busy) return;
    const history = conversationSoFar();
    const id = crypto.randomUUID();
    setMessages((list) => [...list, { id: `${id}-q`, role: "user", text: question },
                                    { id, role: "bot", status: "thinking", question }]);
    setDraft("");
    setBusy(true);
    const update = (fields) => setMessages((list) => list.map((m) => (m.id === id ? { ...m, ...fields } : m)));
    try {
      update({ status: "done", result: await askQuestion(question, history, conversationId) });
    } catch (e) {
      update({ status: "error", error: e });
    } finally {
      setBusy(false);
    }
  }

  function retry(message) {
    setMessages((list) => list.filter((m) => m.id !== message.id && m.id !== `${message.id}-q`));
    send(message.question);
  }

  function prefill(text) {
    setShowSchemes(false);
    setDraft(text);
    requestAnimationFrame(() => box.current?.focus());
  }

  const pickScheme = (s) => prefill(language === "te" ? s.exampleTe : s.exampleEn);
  const tooLong = draft.length > MAX_CHARS;
  const left = MAX_CHARS - draft.length;

  return (
    <div className="app">
      <header className="topbar">
        <span className="wordmark" lang="te">పథకం</span>
        <div className="topbar-actions">
          {messages.length > 0 && (
            <button type="button" className="icon-button" onClick={newChat} aria-label={t.newChat} title={t.newChat}>
              <Svg name="plus" />
            </button>
          )}
          <button type="button" className="schemes-button" aria-expanded={showSchemes}
                  aria-label={t.schemesTitle} onClick={() => setShowSchemes((v) => !v)}>
            <span className="schemes-list-icon"><Svg name="list" /></span>
            <span className="schemes-text">{t.schemesButton}</span>
            <span className="schemes-chevron"><Svg name="chevron" /></span>
          </button>
          <LanguageToggle language={language} onChange={setLanguage} label={t.languageSwitch} />
        </div>
      </header>

      {showSchemes && (
        <SchemesPanel t={t} language={language} onPick={pickScheme} onClose={closeSchemes} />
      )}

      <main className="chat" role="log" aria-live="polite">
        <Welcome t={t} language={language} onExample={send} onScheme={pickScheme} />

        {messages.map((m, i) =>
          m.role === "user" ? (
            <div key={m.id} className="msg msg-user">
              <div className="bubble bubble-user">{m.text}</div>
            </div>
          ) : (
            <BotMessage key={m.id} className={m.status === "error" ? "msg-error" : ""}>
              {m.status === "thinking" && <ThinkingDots label={t.thinking} />}
              {m.status === "error" && (
                <>
                  <p>{errorText(t, m.error)}</p>
                  <button type="button" className="retry" onClick={() => retry(m)} disabled={busy}>{t.retry}</button>
                </>
              )}
              {m.status === "done" && (
                <BotAnswer
                  result={m.result}
                  question={messages[i - 1]?.text}
                  t={t}
                  onCite={setOpenCitation}
                  onSettled={scrollToEnd}
                  followUps={i === messages.length - 1 && !m.result.refused && Boolean(m.result.topic_scheme) && !busy}
                  onFollowUp={send}
                />
              )}
            </BotMessage>
          ),
        )}
        <div ref={end} />
      </main>

      <form className="composer" onSubmit={(e) => { e.preventDefault(); send(draft); }}>
        <div className={`composer-box ${tooLong ? "is-too-long" : ""}`}>
          <label htmlFor="question" className="visually-hidden">{t.placeholder}</label>
          <textarea
            id="question"
            ref={box}
            rows={1}
            value={draft}
            placeholder={t.placeholder}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                send(draft);
              }
            }}
            aria-describedby="composer-note"
          />
          <button type="submit" className="send" disabled={busy || !draft.trim() || tooLong} aria-label={t.send}>
            <Svg name="send" />
          </button>
        </div>
        <p id="composer-note" className={`composer-note ${tooLong ? "is-error" : ""}`}>
          {tooLong ? t.tooLong(MAX_CHARS) : left < 80 ? t.charsLeft(left) : t.footnote}
        </p>
      </form>

      {openCitation && <SourceSlip citation={openCitation} onClose={closeSlip} t={t} />}
    </div>
  );
}
