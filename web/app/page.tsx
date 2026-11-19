"use client";

import { useMemo, useRef, useState, type FormEvent } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import Link from "next/link";

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

type Source = { number: number; title: string; section: string; page: number; url: string; text: string };
type Block = { markdown: string; status: string; notes: string[] };
type Claim = { text: string; status: string; reason: string; cited: number[] };
type Result = {
  answer: string;
  sources: Source[];
  blocks: Block[];
  claims: Claim[];
  queries: string[];
  retries: number;
};
type Step = { node: string; detail: string };

// Questions known to work on the current collection. They give a new visitor somewhere to start.
const EXAMPLES = [
  "What does the FDE-Gym score penalise?",
  "How do AutoSFT and HTN-Orchestrate each use multiple agents or subagents?",
  "Which benchmark is presented as the inaugural tool for intrinsic assessment of agent memory systems?",
];

// What each workflow step is called for the reader.
const STEP_LABEL: Record<string, string> = {
  route: "Checking the question",
  plan: "Planning the search",
  retrieve: "Searching the papers",
  grade: "Reviewing the sources",
  rewrite: "Trying a new search",
  answer: "Writing the answer",
  verify: "Checking each claim",
  decline: "Declining",
  give_up: "No good answer found",
};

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

// fetch is used instead of EventSource because EventSource can only send GET requests,
// and the question should travel in a POST body, not in the URL.
async function* readEvents(response: Response) {
  const reader = response.body!.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const messages = buffer.split(/\r?\n\r?\n/);
    buffer = messages.pop() ?? ""; // the last piece may be half a message, keep it for the next read
    for (const message of messages) {
      const event = /^event: (.*)$/m.exec(message)?.[1];
      const data = /^data: (.*)$/m.exec(message)?.[1];
      if (event && data) yield { event, data: JSON.parse(data) };
    }
  }
}

function summarize(r: Result, steps: Step[], seconds: number): string {
  if (steps.some((s) => s.node === "decline")) return `Declined in ${seconds} s. No search was run.`;
  const searches = steps.filter((s) => s.node === "retrieve").length;
  const rounds = `${searches} ${searches === 1 ? "round" : "rounds"} of searching`;
  if (steps.some((s) => s.node === "give_up")) return `No good answer after ${rounds}, in ${seconds} s.`;
  const supported = r.claims.filter((c) => c.status === "supported").length;
  const claims = r.claims.length > 0 ? `${supported} of ${r.claims.length} claims supported` : "no claims to check";
  return `${rounds}, ${r.sources.length} passages read, ${claims}, in ${seconds} s.`;
}

function StepList({ steps }: { steps: Step[] }) {
  return (
    <ol className="space-y-1 text-left">
      {steps.map((s, i) => (
        <li key={i}>
          <span className="text-ink">{STEP_LABEL[s.node] ?? s.node}</span>
          {s.detail && <span className="text-muted">: {s.detail}</span>}
        </li>
      ))}
    </ol>
  );
}

// Turn "[4]" into a Markdown link to "#source-4", but only when source 4 exists.
function linkCitations(text: string, count: number): string {
  return text.replace(/\[(\d+)\]/g, (match, n) => {
    const i = Number(n);
    return i >= 1 && i <= count ? `[${i}](#source-${i})` : match;
  });
}

// Tailwind removes the browser's default styling, so each element is styled here.
// The citation marker needs to know which source is active, so this is a function, not a constant.
function makeComponents(active: number | null, select: (n: number) => void): Components {
  return {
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
        <table className="w-full border-collapse font-sans text-sm leading-6">{children}</table>
      </div>
    ),
    th: ({ children }) => (
      <th className="border-b border-rule px-2 py-2 text-left align-bottom font-semibold">{children}</th>
    ),
    td: ({ children }) => <td className="border-b border-rule px-2 py-2 align-top">{children}</td>,
    // Only our own citation links become links. Any other link the model writes is shown as plain text.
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
  const [steps, setSteps] = useState<Step[]>([]);
  const [seconds, setSeconds] = useState(0);
  const [active, setActive] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const startedAt = useRef(0);

  function select(n: number) {
    setActive(n);
    // "nearest" scrolls the margin column (or the page, on a phone) only as far as needed
    requestAnimationFrame(() => document.getElementById(`source-${n}`)?.scrollIntoView({ block: "nearest" }));
  }

  const components = useMemo(() => makeComponents(active, select), [active]);

  function submit(e: FormEvent) {
    e.preventDefault();
    run(question);
  }

  async function run(q: string) {
    setQuestion(q);
    setResult(null);
    setSteps([]);
    setActive(null);
    setError("");
    setLoading(true);
    startedAt.current = performance.now();
    try {
      const response = await fetch(`${API}/ask/stream`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: q }),
      });
      if (!response.ok || !response.body) {
        setError(
          response.status === 422
            ? "The question must be between 3 and 500 characters."
            : "The request failed. Try again in a moment."
        );
        return;
      }
      for await (const { event, data } of readEvents(response)) {
        if (event === "step") {
          setSteps((s) => [...s, data as Step]);
        } else if (event === "result") {
          setResult(data as Result);
          setSeconds(Math.round((performance.now() - startedAt.current) / 1000));
        } else if (event === "error") {
          setError((data as { message: string }).message);
        }
      }
    } catch {
      setError("Could not reach the API. Start it with python -m uvicorn arxiv_assistant.api:app, then ask again.");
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
        <h1 className="font-serif text-5xl font-semibold tracking-tight sm:text-6xl">arxiv-assistant</h1>
        <p className="mx-auto mt-6 max-w-[52ch] text-lg leading-7 text-muted">
          Ask a question about recent arXiv papers on retrieval and language models. Every claim in the answer is
          checked against the passage it cites.
        </p>
      </header>

      <form onSubmit={submit} className="mx-auto mt-14 flex max-w-3xl gap-3">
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

            {!loading && !result && (
        <div className="mx-auto mt-6 max-w-3xl text-center">
          <p className="font-sans text-sm text-muted">Not sure what to ask? Try one of these.</p>
          <ul className="mx-auto mt-3 flex max-w-xl flex-col gap-2">
            {EXAMPLES.map((q) => (
              <li key={q}>
                <button
                  type="button"
                  onClick={() => run(q)}
                  className="w-full rounded-sm border border-rule px-3 py-2 text-left font-serif text-base hover:border-ink"
                >
                  {q}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      <p className="mx-auto mt-6 max-w-[62ch] text-center font-sans text-sm leading-6 text-muted">
        The collection is 50 papers from cs.IR and cs.CL, submitted in October 2026. If the papers do not cover a
        topic, the answer says so.
      </p>

      <p className="mx-auto mt-2 max-w-[62ch] text-center font-sans text-sm">
        <Link href="/how-it-works" className="underline underline-offset-2">
          How it works, and how well it works
        </Link>
      </p>

      <div aria-live="polite" className="mx-auto mt-8 max-w-3xl font-sans text-sm leading-6">
        {loading && (
          <div className="flex items-start gap-3">
            <span aria-hidden className="mt-2 h-2 w-2 shrink-0 rounded-full bg-verified motion-safe:animate-pulse" />
            {steps.length === 0 ? (
              <p className="text-muted">
                Starting. The first question after the server starts takes longer while the models load.
              </p>
            ) : (
              <StepList steps={steps} />
            )}
          </div>
        )}
        {!loading && result && (
          <details className="text-muted">
            <summary className="cursor-pointer">{summarize(result, steps, seconds)}</summary>
            <div className="mt-3">
              <StepList steps={steps} />
            </div>
          </details>
        )}
      </div>

      {error && (
        <p role="alert" className="mx-auto mt-10 max-w-[62ch] border-l-2 border-flag pl-4 text-flag">
          {error}
        </p>
      )}

      {result && (
        <div
          className={`mx-auto mt-12 grid gap-12 ${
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
                <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
                  {linkCitations(b.markdown, result.sources.length)}
                </ReactMarkdown>
                {LABEL[b.status] && (
                  <p className="mt-3 font-sans text-sm leading-6 text-flag">
                    {LABEL[b.status]}
                    {(b.status === "partially_supported" || b.status === "unsupported") && b.notes[0]
                      ? ` ${b.notes[0]}`
                      : ""}
                  </p>
                )}
              </section>
            ))}

            {blocks.some((b) => b.status !== "none") && (
              <p className="mt-10 border-t border-rule pt-4 font-sans text-sm leading-6 text-muted">
                A green line means the cited passages support what is written beside it. An amber line means they
                only partly do, or no source is cited, and the note underneath says which.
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
                          <p className="mt-2 font-serif text-base leading-7">{s.text}</p>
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