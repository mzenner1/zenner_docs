import type { Answer, Citation } from "./api";

export interface Exchange {
  id: number;
  question: string;
  answer?: Answer;
  error?: string;
}

export function Entry({ exchange }: { exchange: Exchange }) {
  return (
    <article>
      <h2 className="question">{exchange.question}</h2>
      <Outcome exchange={exchange} />
    </article>
  );
}

function Outcome({ exchange: { answer, error } }: { exchange: Exchange }) {
  if (error) {
    return (
      <div className="notice error" role="alert">
        <strong>Could not get an answer</strong>
        <p>{error}</p>
      </div>
    );
  }
  if (!answer) return <p className="pending">Searching your documents…</p>;
  if (!answer.found) {
    return (
      <div className="notice not-found">
        <strong>{answer.answer}</strong>
        <p>
          Your indexed files don’t contain enough to answer this. Try the words the document
          itself would use, or re-index if you added a file recently.
        </p>
      </div>
    );
  }
  return (
    <>
      <p className="answer">{answer.answer}</p>
      <h3>
        {answer.citations.length === 1 ? "1 source" : `${answer.citations.length} sources`}
      </h3>
      <ul className="citations">
        {answer.citations.map((citation, index) => (
          <li key={index}>
            <CitationCard citation={citation} open={index === 0} />
          </li>
        ))}
      </ul>
    </>
  );
}

function CitationCard({ citation, open }: { citation: Citation; open: boolean }) {
  return (
    <details className="citation" open={open}>
      <summary>
        <span className="file">{citation.file}</span>
        <span className="place">
          {citation.page !== undefined ? `Page ${citation.page}` : citation.section}
        </span>
      </summary>
      <blockquote>{citation.snippet}</blockquote>
    </details>
  );
}
