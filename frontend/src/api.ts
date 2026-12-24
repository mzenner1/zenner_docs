export interface Citation {
  file: string;
  page?: number;
  section?: string;
  snippet: string;
}

export interface Answer {
  answer: string;
  citations: Citation[];
  found: boolean;
}

export interface IndexedDocument {
  file: string;
  pages: number | null;
  chunks: number;
  indexed_at: string;
  error: string | null;
}

export interface DocumentList {
  documents: IndexedDocument[];
  last_indexed: string | null;
}

export interface ReindexResult {
  added: number;
  updated: number;
  unchanged: number;
  removed: number;
  errors: { file: string; error: string }[];
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api/${path}`, init);
  } catch {
    throw new Error("Could not reach the server.");
  }
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = (body as { detail?: unknown } | null)?.detail;
    if (typeof detail === "string") throw new Error(detail);
    throw new Error(
      response.status === 502 || response.status === 503
        ? "The backend is not running."
        : `Request failed (HTTP ${response.status}).`,
    );
  }
  if (body === null) throw new Error("The server sent an unexpected response.");
  return body as T;
}

export const getDocuments = () => request<DocumentList>("docs");

export const reindex = () => request<ReindexResult>("reindex", { method: "POST" });

export const ask = (question: string) =>
  request<Answer>("ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });

export const errorMessage = (error: unknown) =>
  error instanceof Error ? error.message : "Something went wrong.";
