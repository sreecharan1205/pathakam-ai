// AnswerText.jsx - shows an answer the way chat assistants do, with clickable citations.
//
// The answer comes from the backend as plain text with a little Markdown:
//   - "[1]" after each fact               -> a kumkum "bottu" (dot); clicking it opens that source
//   - lines starting with "- " or "* "   -> a bulleted list
//   - lines starting with "1. ", "2. "   -> a numbered list
//   - **bold** words                      -> bold
//   - web addresses (in refusals)         -> links
// The text is never inserted as HTML, so nothing in it can run as code.

const INLINE = /(\[\d{1,2}\]|\*\*[^*]+\*\*|https?:\/\/[^\s)]+)/g;
// the last word before citations, the citations, and a full stop after them stay on one line
const CITED_END = /(\S*(?:\s*\[\d{1,2}\])+[.,;:!?।]?)/g;

function Pieces({ text, citations, onCite, t }) {
  return text.split(INLINE).filter(Boolean).map((part, i) => {
    const cite = part.match(/^\[(\d{1,2})\]$/);
    if (cite) {
      const citation = citations.find((c) => c.n === Number(cite[1]));
      if (!citation) return null; // a number the backend did not confirm: hide it
      return (
        <button
          key={i}
          type="button"
          className="bottu"
          onClick={() => onCite(citation)}
          aria-label={`${t.source} ${citation.n}: ${citation.doc_title}, ${t.page(citation.page)}`}
        >
          {citation.n}
        </button>
      );
    }
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return <strong key={i}>{part.slice(2, -2)}</strong>;
    }
    if (/^https?:\/\//.test(part)) {
      return <a key={i} href={part} target="_blank" rel="noreferrer">{part}</a>;
    }
    return <span key={i}>{part}</span>;
  });
}

function Inline(props) {
  return props.text.split(CITED_END).filter(Boolean).map((piece, i) =>
    /\[\d{1,2}\]/.test(piece) ? (
      <span key={i} className="cite-group"><Pieces {...props} text={piece} /></span>
    ) : (
      <Pieces key={i} {...props} text={piece} />
    ),
  );
}

// While the answer is being "typed", the cut-off end may hold half a marker ("[1", "**Rs"): hide it
export function tidyPartial(text) {
  let tidy = text.replace(/\[\d{0,2}$/, "");
  if ((tidy.match(/\*\*/g) || []).length % 2 === 1) tidy = tidy.replace(/\*\*(?!.*\*\*)/, "");
  return tidy;
}

export default function AnswerText({ text, citations, onCite, t }) {
  const blocks = [];
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    if (!line) continue;
    const bullet = line.match(/^[-*•]\s+(.*)$/);
    const numbered = line.match(/^\d{1,2}[.)]\s+(.*)$/);
    const type = bullet ? "ul" : numbered ? "ol" : "p";
    const content = bullet?.[1] ?? numbered?.[1] ?? line;
    const last = blocks[blocks.length - 1];
    if (type !== "p" && last?.type === type) last.items.push(content);
    else blocks.push({ type, items: [content] });
  }
  const props = { citations, onCite, t };
  return (
    <div className="answer-text">
      {blocks.map((block, i) => {
        if (block.type === "p") return <p key={i}><Inline {...props} text={block.items[0]} /></p>;
        const List = block.type;
        return (
          <List key={i}>
            {block.items.map((item, j) => <li key={j}><Inline {...props} text={item} /></li>)}
          </List>
        );
      })}
    </div>
  );
}
