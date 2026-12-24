import { type FormEvent, type KeyboardEvent, useEffect, useRef, useState } from "react";
import { type Answer, ask, errorMessage } from "./api";
import { DocumentPanel } from "./DocumentPanel";
import { Entry, type Exchange } from "./Entry";

export function App() {
  const [exchanges, setExchanges] = useState<Exchange[]>([]);
  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const nextId = useRef(1);
  const latest = useRef<HTMLLIElement>(null);

  useEffect(() => {
    latest.current?.scrollIntoView({ block: "start" });
  }, [exchanges.length]);

  async function submit(event?: FormEvent) {
    event?.preventDefault();
    const text = question.trim();
    if (!text || asking) return;

    const id = nextId.current++;
    const update = (change: { answer?: Answer; error?: string }) =>
      setExchanges((all) => all.map((item) => (item.id === id ? { ...item, ...change } : item)));

    setExchanges((all) => [...all, { id, question: text }]);
    setQuestion("");
    setAsking(true);
    try {
      update({ answer: await ask(text) });
    } catch (error) {
      update({ error: errorMessage(error) });
    } finally {
      setAsking(false);
    }
  }

  function onKeyDown(event: KeyboardEvent) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      void submit();
    }
  }

  return (
    <div className="layout">
      <DocumentPanel />
      <main>
        {exchanges.length === 0 ? (
          <div className="intro">
            <h2>Ask your documents</h2>
            <p>
              Answers come only from the files in your docs folder, with the page or section
              they were found in.
            </p>
          </div>
        ) : (
          <ol className="exchanges" aria-live="polite">
            {exchanges.map((item, index) => (
              <li key={item.id} ref={index === exchanges.length - 1 ? latest : undefined}>
                <Entry exchange={item} />
              </li>
            ))}
          </ol>
        )}
        <form className="ask" onSubmit={submit}>
          <label htmlFor="question">Question</label>
          <div className="ask-row">
            <textarea
              id="question"
              rows={2}
              maxLength={2000}
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              onKeyDown={onKeyDown}
              autoFocus
            />
            <button type="submit" className="primary" disabled={asking || !question.trim()}>
              Ask
            </button>
          </div>
          <p className="hint">Each question is answered on its own, without earlier ones.</p>
        </form>
      </main>
    </div>
  );
}
