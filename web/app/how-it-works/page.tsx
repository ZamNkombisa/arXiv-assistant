import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = {
  title: "How it works | arxiv-assistant",
  description:
    "The steps behind each answer, how they were measured, and where they fall short.",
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
    body: "The answer is split into claims, each tied to the passages it cites. A sentence with no citation of its own borrows the citation of the next sentence in its paragraph, so a paragraph cited once at the end counts as cited. A judge model compares each claim with those passages. A sentence with no citation at all, or a citation to a passage that does not exist, is caught by plain code. If the judge fails, the claim is marked as not checked, never as supported. This checks that the cited passage says what the answer says. It does not check that the paper is right.",
  },
];

function DataTable({
  caption,
  head,
  rows,
}: {
  caption: string;
  head: string[];
  rows: string[][];
}) {
  return (
    <div className="mt-6 overflow-x-auto">
      <table className="w-full border-collapse font-sans text-sm leading-6">
        <caption className="pb-3 text-left text-muted">{caption}</caption>
        <thead>
          <tr>
            {head.map((h, i) => (
              <th
                key={h}
                scope="col"
                className={`border-b border-rule px-2 py-2 align-bottom font-semibold ${
                  i === 0 ? "text-left" : "text-right"
                }`}
              >
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r[0]}>
              {r.map((cell, i) =>
                i === 0 ? (
                  <th
                    key={i}
                    scope="row"
                    className="border-b border-rule px-2 py-2 text-left font-medium"
                  >
                    {cell}
                  </th>
                ) : (
                  <td
                    key={i}
                    className="border-b border-rule px-2 py-2 text-right tabular-nums"
                  >
                    {cell}
                  </td>
                ),
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function HowItWorks() {
  return (
    <main className="mx-auto max-w-3xl px-6 py-16">
      <Link
        href="/"
        className="font-sans text-sm text-muted underline underline-offset-2"
      >
        Back to the assistant
      </Link>

      <h1 className="mt-8 font-serif text-5xl font-semibold tracking-tight">
        How it works
      </h1>
      <p className="mt-6 max-w-[62ch] font-serif text-lg leading-8">
        This is a small project: 50 recent arXiv papers, one person, and free
        tools. This page shows what happens to a question, how I measured it,
        and where it falls short.
      </p>

      <section className="mt-14">
        <h2 className="font-serif text-2xl font-semibold">
          What happens to a question
        </h2>
        <ol className="mt-6 max-w-[62ch] list-decimal space-y-7 pl-6 marker:text-muted">
          {STEPS.map((s) => (
            <li key={s.name} className="pl-2">
              <h3 className="font-sans font-medium">{s.name}</h3>
              <p className="mt-1 font-serif text-lg leading-8">{s.body}</p>
            </li>
          ))}
        </ol>
        <p className="mt-8 max-w-[62ch] font-serif text-lg leading-8">
          Two steps can end a question early. An off-topic question stops after
          the first step and gets a short decline. A question whose sources are
          still not good enough after two new searches gets an honest "no good
          answer" and no source list.
        </p>
        <p className="mt-4 max-w-[62ch] font-serif text-lg leading-8">
          Two language models share the work, both on Groq's free tier. The
          larger one, gpt-oss-120b, writes the answer and judges the claims. The
          smaller one, gpt-oss-20b, checks the question, plans the search and
          reviews the sources. Two small models run on my own machine for the
          search itself: one turns text into embeddings, and the other rereads
          the best candidates.
        </p>
      </section>

      <section className="mt-16">
        <h2 className="font-serif text-2xl font-semibold">
          How it was measured
        </h2>
        <p className="mt-6 max-w-[62ch] font-serif text-lg leading-8">
          To test the search I wrote 30 questions, each from a random passage in
          the body of a paper. A model drafted them and I checked every one
          against its passage. Of 50 drafts, 20 were dropped because the passage
          did not contain the answer or the PDF text was garbled. The test is
          whether the search returns the passage the question came from.
        </p>

        <h3 className="mt-10 font-sans text-lg font-medium">
          Finding the right passage
        </h3>
        <DataTable
          caption="Number of the 30 questions where the right passage appeared at each rank."
          head={[
            "Method",
            "Ranked first",
            "In the top 5",
            "In the top 10",
            "Time per search",
          ]}
          rows={[
            ["By meaning only", "18", "20", "24", "about 40 ms"],
            ["By exact words only", "18", "28", "28", "about 25 ms"],
            ["Both, merged", "18", "27", "28", "about 50 ms"],
            ["Both, merged, then reranked", "24", "28", "30", "about 2.5 s"],
          ]}
        />
        <p className="mt-6 max-w-[62ch] font-serif text-lg leading-8">
          Searching by exact words found the right passage far more often than
          searching by meaning alone. I expect that gap to be inflated, because
          my questions were written from the passages and share their exact
          names and numbers. Merging the two did not beat exact words on their
          own. Rereading the best candidates put the right passage first for 24
          questions instead of 18, and in the top 5 for one more, but it was
          about fifty times slower, on a laptop processor, than the search
          before it. On this evidence I cannot justify that cost.
        </p>
        <p className="mt-4 max-w-[62ch] font-serif text-lg leading-8">
          Read these with care. With 30 questions, one question is worth about
          three percentage points, so only large gaps mean anything. A miss is
          also counted strictly: neighbouring passages overlap by 40 words, so
          the answer often sits in the passage next door and still counts as a
          miss. After I cleaned the PDF text (removing arXiv margin stamps and
          false section headings), I re-ran this table on the same questions and
          the numbers did not change in any way I would call real.
        </p>
      </section>
    </main>
  );
}
