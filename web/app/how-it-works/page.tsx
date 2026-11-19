import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = {
  title: "How it works | arxiv-assistant",
  description: "The steps behind each answer, how they were measured, and where they fall short.",
};

const STEPS = [
  {
    name: "Check the question",
    body: "A small language model decides whether the question is about the papers at all. It is told to lean towards letting questions through, because wrongly refusing a real question costs more than wasting a few calls on an off-topic one. If this step fails, the question goes through.",
  },
  {
    name: "Plan the search",
    body: "If the question names several papers or methods, it is split into up to three separate searches, so each one gets a share of the evidence. A question about one thing is searched as written.",
  },
  {
    name: "Search the papers",
    body: "Each search runs two ways: by meaning, using embeddings, and by exact words, using Postgres full-text search. The two ranked lists are merged by rank position, and a second model rereads the best candidates against the question. The final evidence is five passages.",
  },
  {
    name: "Review the sources",
    body: "A small model checks whether the passages can actually answer the question. If not, it writes a better search and tries again, at most twice. After that the system says it has no good answer, and does not write one.",
  },
  {
    name: "Write the answer",
    body: "A larger model writes the answer using only the numbered passages, and cites them as [1], [2] and so on. It is told to say so when the passages do not contain the answer.",
  },
  {
    name: "Check each claim",
    body: "The answer is split into claims, each tied to the passages it cites. A judge model compares each claim with those passages. A sentence with no citation, or a citation to a passage that does not exist, is caught by plain code. If the judge fails, the claim is marked as not checked, never as supported.",
  },
];

export default function HowItWorks() {
  return (
    <main className="mx-auto max-w-3xl px-6 py-16">
      <Link href="/" className="font-sans text-sm text-muted underline underline-offset-2">
        Back to the assistant
      </Link>

      <h1 className="mt-8 font-serif text-5xl font-semibold tracking-tight">How it works</h1>
      <p className="mt-6 max-w-[62ch] font-serif text-lg leading-8">
        This is a small project: 50 recent arXiv papers, one person, and free tools. This page shows what happens to
        a question, how I measured it, and where it falls short.
      </p>

      <section className="mt-14">
        <h2 className="font-serif text-2xl font-semibold">What happens to a question</h2>
        <ol className="mt-6 max-w-[62ch] list-decimal space-y-7 pl-6 marker:text-muted">
          {STEPS.map((s) => (
            <li key={s.name} className="pl-2">
              <h3 className="font-sans font-medium">{s.name}</h3>
              <p className="mt-1 font-serif text-lg leading-8">{s.body}</p>
            </li>
          ))}
        </ol>
        <p className="mt-8 max-w-[62ch] font-serif text-lg leading-8">
          Two steps can end a question early. An off-topic question stops after the first step and gets a short
          decline. A question whose sources are still not good enough after two new searches gets an honest "no good
          answer" and no source list.
        </p>
        <p className="mt-4 max-w-[62ch] font-serif text-lg leading-8">
          Two models share the work. The larger one, gpt-oss-120b, writes the answer and judges the claims. The
          smaller one, gpt-oss-20b, checks the question, plans the search and reviews the sources. Both run on
          Groq's free tier.
        </p>
      </section>
    </main>
  );
}