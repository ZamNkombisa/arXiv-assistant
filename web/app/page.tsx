"use client";

import { useState, type FormEvent } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

type Source = { number: number; title: string; section: string; page: number; url: string; text: string };
type Result = { answer: string; sources: Source[] };

// Turn "[4]" into a Markdown link to "#source-4", but only when source 4 exists.
function linkCitations(text: string, count: number): string {
  return text.replace(/\[(\d+)\]/g, (match, n) => {
    const i = Number(n);
    return i >= 1 && i <= count ? `[${i}](#source-${i})` : match;
  });
}

// Tailwind removes the browser's default styling, so each element is styled here.
const markdown: Components = {
  p: ({ children }) => <p className="mt-5 first:mt-0">{children}</p>,
  strong: ({ children }) => <strong className="font-semibold">{children}</strong>,
  em: ({ children }) => <em className="italic">{children}</em>,
  ul: ({ children }) => <ul className="mt-5 list-disc space-y-2 pl-6">{children}</ul>,
  ol: ({ children }) => <ol className="mt-5 list-decimal space-y-2 pl-6">{children}</ol>,
  li: ({ children }) => <li>{children}</li>,
  h1: ({ children }) => <h3 className="mt-8 text-xl font-semibold">{children}</h3>,
  h2: ({ children }) => <h3 className="mt-8 text-xl font-semibold">{children}</h3>,
  h3: ({ children }) => <h3 className="mt-8 text-xl font-semibold">{children}</h3>,
  code: ({ children }) => <code className="rounded-sm bg-white px-1 py-0.5 text-[0.9em]">{children}</code>,
  table: ({ children }) => (
    <div className="mt-6 overflow-x-auto">
      <table className="w-full border-collapse text-base">{children}</table>
    </div>
  ),
  th: ({ children }) => <th className="border-b border-rule px-3 py-2 text-left align-bottom font-semibold">{children}</th>,
  td: ({ children }) => <td className="border-b border-rule px-3 py-2 align-top">{children}</td>,
  // Only our own citation links become links. Any other link the model writes is shown as plain text.
  a: ({ href, children }) =>
    href?.startsWith("#source-") ? (
      <a
        href={href}
        aria-label={`Go to source ${href.replace("#source-", "")}`}
        className="mx-0.5 align-super font-sans text-[0.65em] font-medium text-verified underline-offset-2 hover:underline"
      >
        [{children}]
      </a>
    ) : (
      <>{children}</>
    ),
};

export default function Home() {
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function ask(e: FormEvent) {
    e.preventDefault();
    setResult(null);
    setError("");
    setLoading(true);
    try {
      const response = await fetch(`${API}/ask`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question }),
      });
      if (!response.ok) {
        setError(
          response.status === 422
            ? "The question must be between 3 and 500 characters."
            : "The request failed. Try again in a moment."
        );
        return;
      }
      const data = await response.json();
      setResult({ answer: data.answer, sources: data.sources });
    } catch {
      setError("Could not reach the API. Start it with python -m uvicorn arxiv_assistant.api:app, then ask again.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="mx-auto max-w-3xl px-6 py-16">
      <header className="text-center">
        <h1 className="font-serif text-5xl font-semibold tracking-tight sm:text-6xl">arxiv-assistant</h1>
        <p className="mx-auto mt-6 max-w-[52ch] text-lg leading-7 text-muted">
          Ask a question about recent arXiv papers on retrieval and language models. Every claim in the answer is
          checked against the passage it cites.
        </p>
      </header>

      <form onSubmit={ask} className="mt-14 flex gap-3">
        <input
          className="flex-1 rounded-sm border border-rule bg-white px-4 py-3 text-ink placeholder:text-muted"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="What does the FDE-Gym score penalise?"
          maxLength={500}
          aria-label="Your question"
        />
        <button
          className="rounded-sm bg-ink px-5 py-3 font-medium text-paper disabled:opacity-40"
          disabled={loading || question.trim().length < 3}
        >
          {loading ? "Asking" : "Ask"}
        </button>
      </form>

      {error && (
        <p role="alert" className="mx-auto mt-10 max-w-[62ch] border-l-2 border-flag pl-4 text-flag">
          {error}
        </p>
      )}

      {result && (
        <>
          <article className="mx-auto mt-16 max-w-[62ch] font-serif text-lg leading-8">
            <ReactMarkdown remarkPlugins={[remarkGfm]} components={markdown}>
              {linkCitations(result.answer, result.sources.length)}
            </ReactMarkdown>
          </article>

          {result.sources.length > 0 && (
            <section className="mx-auto mt-14 max-w-[62ch] border-t border-rule pt-8">
              <h2 className="text-lg font-semibold">Sources</h2>
              <ol className="mt-4 space-y-5">
                {result.sources.map((s) => (
                  <li key={s.number} id={`source-${s.number}`} className="scroll-mt-8">
                    <a
                      href={s.url}
                      target="_blank"
                      rel="noreferrer"
                      className="font-medium underline underline-offset-2"
                    >
                      [{s.number}] {s.title}
                    </a>
                    <div className="text-sm text-muted">
                      {s.section}, page {s.page}
                    </div>
                    <details className="mt-1">
                      <summary className="cursor-pointer text-sm text-muted">Show the passage</summary>
                      <p className="mt-2 font-serif text-base leading-7">{s.text}</p>
                    </details>
                  </li>
                ))}
              </ol>
            </section>
          )}
        </>
      )}
    </main>
  );
}