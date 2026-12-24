import { useEffect, useState } from "react";
import {
  type DocumentList,
  type IndexedDocument,
  type ReindexResult,
  errorMessage,
  getDocuments,
  reindex,
} from "./api";

const count = (n: number, noun: string) => `${n} ${noun}${n === 1 ? "" : "s"}`;

function summarize(result: ReindexResult): string {
  const parts = [
    result.added && `${result.added} added`,
    result.updated && `${result.updated} updated`,
    result.removed && `${result.removed} removed`,
    result.errors.length && count(result.errors.length, "problem"),
  ].filter(Boolean);
  return parts.length ? `Done: ${parts.join(", ")}.` : "Everything is already up to date.";
}

export function DocumentPanel() {
  const [list, setList] = useState<DocumentList>();
  const [message, setMessage] = useState("");
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);

  async function run(action: () => Promise<string>) {
    setBusy(true);
    setFailed(false);
    try {
      setMessage(await action());
      setList(await getDocuments());
    } catch (error) {
      setFailed(true);
      setMessage(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    void run(async () => "");
  }, []);

  return (
    <aside>
      <h1>Zenner Docs</h1>
      <button
        type="button"
        disabled={busy}
        onClick={() => run(async () => summarize(await reindex()))}
      >
        {busy && list ? "Re-indexing…" : "Re-index Docs"}
      </button>
      <p className={failed ? "status failed" : "status"} role="status">
        {message}
      </p>
      {list && (
        <details className="documents" open={window.innerWidth > 760}>
          <summary>{count(list.documents.length, "document")}</summary>
          {list.documents.length === 0 ? (
            <p className="status">
              Add PDF, Markdown or TXT files to <code>data/docs</code>, then re-index.
            </p>
          ) : (
            <ul>
              {list.documents.map((document) => (
                <DocumentRow key={document.file} document={document} />
              ))}
            </ul>
          )}
          {list.last_indexed && (
            <p className="status">Last indexed {new Date(list.last_indexed).toLocaleString()}</p>
          )}
        </details>
      )}
    </aside>
  );
}

function DocumentRow({ document }: { document: IndexedDocument }) {
  const size = [
    document.pages !== null && count(document.pages, "page"),
    count(document.chunks, "chunk"),
  ].filter(Boolean);
  return (
    <li title={`Indexed ${new Date(document.indexed_at).toLocaleString()}`}>
      <span className="file">{document.file}</span>
      <span className={document.error ? "meta failed" : "meta"}>
        {document.error ?? size.join(", ")}
      </span>
    </li>
  );
}
