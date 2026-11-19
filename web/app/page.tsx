"use client";

import { useMemo, useState, type FormEvent } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

type Source = {
  number: number;
  title: string;
  section: string;
  page: number;
  url: string;
  text: string;
};
type Block = { markdown: string; status: string; notes: string[] };
type Result = { answer: string; sources: Source[]; blocks: Block[] };

// The line beside a paragraph says what the verifier found. Colour is never the only signal:
// anything that is not fully supported also gets a sentence of text underneath.
const RULE: Record<string, string> = {
  supported: "border-verified",
  partially_supported: "border-flag border-dashed",
  uncited: "border-flag",
  unsupported: "border-flag",
  invalid_citation: "border-flag",
  unverified: "border-flag",
  none: "border-transparent",
};

const LABEL: Record<string, string> = {
  partially_supported: "Only partly supported by the cited passage.",
  uncited: "No source is cited for this.",
  unsupported: "The cited passage does not support this.",
  invalid_citation: "This cites a source that does not exist.",
  unverified: "This could not be checked.",
};

// Turn "[4]" into a Markdown link to "#source-4", but only when source 4 exists.
function linkCitations(text: string, count: number): string {
  return text.replace(/\[(\d+)\]/g, (match, n) => {
    const i = Number(n);
    return i >= 1 && i <= count ? `[${i}](#source-${i})` : match;
  });
}

// Tailwind removes the browser's default styling, so each element is styled here.
// The citation marker needs to know which source is active, so this is a function, not a constant.
function makeComponents(
  active: number | null,
  select: (n: number) => void,
): Components {
  return {
    p: ({ children }) => <p className="mt-5 first:mt-0">{children}</p>,
    strong: ({ children }) => (
      <strong className="font-semibold">{children}</strong>
    ),
    em: ({ children }) => <em className="italic">{children}</em>,
    ul: ({ children }) => (
      <ul className="mt-5 list-disc space-y-2 pl-6">{children}</ul>
    ),
    ol: ({ children }) => (
      <ol className="mt-5 list-decimal space-y-2 pl-6">{children}</ol>
    ),
    li: ({ children }) => <li>{children}</li>,
    h1: ({ children }) => (
      <h3 className="mt-8 text-xl font-semibold">{children}</h3>
    ),
    h2: ({ children }) => (
      <h3 className="mt-8 text-xl font-semibold">{children}</h3>
    ),
    h3: ({ children }) => (
      <h3 className="mt-8 text-xl font-semibold">{children}</h3>
    ),
    code: ({ children }) => (
      <code className="rounded-sm bg-white px-1 py-0.5 text-[0.9em]">
        {children}
      </code>
    ),
    table: ({ children }) => (
      <div className="mt-6 overflow-x-auto">
        <table className="w-full border-collapse font-sans text-sm leading-6">
          {children}
        </table>
      </div>
    ),
    th: ({ children }) => (
      <th className="border-b border-rule px-2 py-2 text-left align-bottom font-semibold">
        {children}
      </th>
    ),
    td: ({ children }) => (
      <td className="border-b border-rule px-2 py-2 align-top">{children}</td>
    ),

    a: ({ href, children }) => {
      if (!href?.startsWith("#source-")) return <>{children}</>;
      const n = Number(href.replace("#source-", ""));
      return (
        <a
          href={href}
          onClick={(e) => {
            e.preventDefault();
            select(n);
          }}
          aria-label={`Show source ${n}`}
          className={`mx-0.5 align-super font-sans text-[0.65em] font-medium underline-offset-2 hover:underline ${
            active === n ? "text-ink underline" : "text-verified"
          }`}
        >
          [{children}]
        </a>
      );
    },
  };
}

export default function Home() {
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState<Result | null>(null);
  const [active, setActive] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  function select(n: number) {
    setActive(n);
    // "nearest" scrolls the margin column (or the page, on a phone) only as far as needed
    requestAnimationFrame(() =>
      document
        .getElementById(`source-${n}`)
        ?.scrollIntoView({ block: "nearest" }),
    );
  }

  const components = useMemo(() => makeComponents(active, select), [active]);

  async function ask(e: FormEvent) {
    e.preventDefault();
    setResult(null);
    setActive(null);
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
            : "The request failed. Try again in a moment.",
        );
        return;
      }
      const data = await response.json();
      setResult({
        answer: data.answer,
        sources: data.sources,
        blocks: data.blocks,
      });
    } catch {
      setError(
        "Could not reach the API. Start it with python -m uvicorn arxiv_assistant.api:app, then ask again.",
      );
    } finally {
      setLoading(false);
    }
  }

  const blocks: Block[] = result
    ? result.blocks.length > 0
      ? result.blocks
      : [{ markdown: result.answer, status: "none", notes: [] }]
    : [];

  return (
    <main className="mx-auto max-w-6xl px-6 py-16">
      <header className="mx-auto max-w-3xl text-center">
        <h1 className="font-serif text-5xl font-semibold tracking-tight sm:text-6xl">
          arxiv-assistant
        </h1>
        <p className="mx-auto mt-6 max-w-[52ch] text-lg leading-7 text-muted">
          Ask a question about recent arXiv papers on retrieval and language
          models. Every claim in the answer is checked against the passage it
          cites.
        </p>
      </header>

      <form onSubmit={ask} className="mx-auto mt-14 flex max-w-3xl gap-3">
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
        <p
          role="alert"
          className="mx-auto mt-10 max-w-[62ch] border-l-2 border-flag pl-4 text-flag"
        >
          {error}
        </p>
      )}

      {result && (
        <div
          className={`mx-auto mt-16 grid gap-12 ${
            result.sources.length > 0
              ? "max-w-2xl lg:max-w-none lg:grid-cols-[minmax(0,62ch)_22rem] lg:justify-center"
              : "max-w-2xl"
          }`}
        >
          <article className="font-serif text-lg leading-8">
            {blocks.map((b, i) => (
              <section
                key={i}
                className={`border-l-[3px] pl-5 ${RULE[b.status] ?? "border-transparent"} ${i > 0 ? "mt-8" : ""}`}
              >
                <ReactMarkdown
                  remarkPlugins={[remarkGfm]}
                  components={components}
                >
                  {linkCitations(b.markdown, result.sources.length)}
                </ReactMarkdown>
                {LABEL[b.status] && (
                  <p className="mt-3 font-sans text-sm leading-6 text-flag">
                    {LABEL[b.status]}
                    {(b.status === "partially_supported" ||
                      b.status === "unsupported") &&
                    b.notes[0]
                      ? ` ${b.notes[0]}`
                      : ""}
                  </p>
                )}
              </section>
            ))}

            {blocks.some((b) => b.status !== "none") && (
              <p className="mt-10 border-t border-rule pt-4 font-sans text-sm leading-6 text-muted">
                A green line means the cited passages support what is written
                beside it. An amber line means they only partly do, or no source
                is cited, and the note underneath says which.
              </p>
            )}
          </article>

          {result.sources.length > 0 && (
            <aside
              aria-label="Sources"
              className="border-t border-rule pt-8 lg:sticky lg:top-8 lg:max-h-[calc(100vh-4rem)] lg:self-start lg:overflow-y-auto lg:border-t-0 lg:pt-0"
            >
              <h2 className="text-lg font-semibold">Sources</h2>
              <ol className="mt-4 space-y-5">
                {result.sources.map((s) => {
                  const isActive = active === s.number;
                  return (
                    <li
                      key={s.number}
                      id={`source-${s.number}`}
                      className={`border-l-2 pl-4 ${isActive ? "border-ink" : "border-transparent"}`}
                    >
                      <button
                        type="button"
                        onClick={() => setActive(isActive ? null : s.number)}
                        aria-expanded={isActive}
                        className="text-left font-medium"
                      >
                        [{s.number}] {s.title}
                      </button>
                      <div className="text-sm text-muted">
                        {s.section}, page {s.page}
                      </div>
                      {isActive && (
                        <>
                          <p className="mt-2 font-serif text-base leading-7">
                            {s.text}
                          </p>
                          <a
                            href={s.url}
                            target="_blank"
                            rel="noreferrer"
                            className="mt-2 inline-block text-sm underline underline-offset-2"
                          >
                            Open on arXiv
                          </a>
                        </>
                      )}
                    </li>
                  );
                })}
              </ol>
            </aside>
          )}
        </div>
      )}
    </main>
  );
}
