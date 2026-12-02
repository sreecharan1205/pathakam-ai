// SourceSlip.jsx - the panel that slides in when a citation is clicked (requirement UI-2).
// It looks like a file slip with a page stamp. It loads the full passage from GET /chunks/{id}
// and shows the document name, page, date, the passage itself and a link to the original
// government document. Its labels follow the interface language (t, from i18n.js); the passage
// is shown as it is in the document.
import { useEffect, useRef, useState } from "react";
import { getPassage } from "./api.js";
import { errorText } from "./i18n.js";

function formatDate(iso, locale) {
  if (!iso) return null;
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleDateString(locale, { day: "numeric", month: "long", year: "numeric" });
}

export default function SourceSlip({ citation, onClose, t }) {
  const [passage, setPassage] = useState(null);
  const [error, setError] = useState(null);
  const closeButton = useRef(null);

  useEffect(() => {
    let active = true;
    setPassage(null);
    setError(null);
    getPassage(citation.chunk_id)
      .then((p) => active && setPassage(p))
      .catch((e) => active && setError(e));
    closeButton.current?.focus(); // keyboard users land inside the panel
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => {
      active = false;
      window.removeEventListener("keydown", onKey);
    };
  }, [citation, onClose]);

  const date = formatDate(citation.published, t.dateLocale);

  return (
    <>
      <div className="slip-backdrop" onClick={onClose} aria-hidden="true" />
      <aside className="slip" role="dialog" aria-modal="true" aria-labelledby="slip-title">
        <div className="slip-head">
          <span className="slip-label">
            {t.source} <span className="bottu bottu-large">{citation.n}</span>
          </span>
          <button ref={closeButton} type="button" className="slip-close" onClick={onClose}>
            {t.close}
          </button>
        </div>
        <h2 id="slip-title" className="slip-title" lang="en">{citation.doc_title}</h2>
        <p className="slip-meta">
          <span className="page-stamp">{t.page(citation.page)}</span>
          {date && <span>{t.issued(date)}</span>}
        </p>

        <div className="slip-passage" lang={passage?.language === "te" ? "te" : "en"}>
          {error && <p className="slip-error">{errorText(t, error)}</p>}
          {!passage && !error && <p className="slip-loading">{t.opening}</p>}
          {passage && passage.text.split("\n").map((line, i) => <p key={i}>{line}</p>)}
        </div>

        {citation.source_url && (
          <a className="slip-link" href={citation.source_url} target="_blank" rel="noreferrer">
            {t.openOriginal}
          </a>
        )}
        <p className="slip-note">{t.scanNote}</p>
      </aside>
    </>
  );
}
