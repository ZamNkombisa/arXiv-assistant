"use client";

import { useState, type FormEvent } from "react";

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

export default function Home() {
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function ask(e: FormEvent) {
    e.preventDefault();
    setAnswer("");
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
      setAnswer(data.answer);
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

      {answer && (
        <p className="mx-auto mt-16 max-w-[62ch] whitespace-pre-wrap font-serif text-lg leading-8">{answer}</p>
      )}
    </main>
  );
}