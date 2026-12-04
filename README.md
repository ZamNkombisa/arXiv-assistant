# arxiv-assistant

A research assistant for recent arXiv papers. You ask a question, it searches the papers, writes an answer with numbered citations, and then checks every claim in that answer against the passage it cites. When the papers do not contain an answer, it says so.

This is a portfolio project, and it is small on purpose: 50 papers from `cs.IR` and `cs.CL`, submitted in October 2026, split into about 2,400 passages. I built it to learn LangChain and LangGraph and to find out where a retrieval system actually breaks. A large part of this README is therefore about measurement and limitations, not features. Everything below was run on the real data. Nothing here has been tested at the scale I first planned (tens of thousands of papers), and there is no public demo, for a reason explained at the end.

[Watch a 2 minute demo](https://drive.google.com/file/d/1lqX-S7qaeY_8QtcmtFqob4aQrmxDQspC/view?usp=sharing)

## What it does

```
question
  -> check ---- off topic ------------------------------> short decline
  -> plan (1 to 3 searches)
  -> search (by meaning and by exact words, merged, reranked)
  -> review ---- not good enough, retries left --> new search --> search
            \-- not good enough, no retries left ------> "no good answer"
  -> write the answer (cited as [1], [2])
  -> check each claim against the passage it cites
```

The web page shows the answer in a reading column with the sources in a margin beside it. A line beside each paragraph shows what the checker found: green when the cited passages support it, amber when they only partly do or when no source is cited, with a sentence underneath saying which. The workflow steps appear live while the question runs.

## Results at a glance

Search results are from the final index, on 30 questions. The whole-answer figures are from the index before I cleaned the PDF text, and are explained in the evaluation section.

| | |
|---|---|
| Right passage ranked first (merged search, then reranked) | 24 of 30 |
| Right passage in the top 5 | 28 of 30 |
| Right paper in the top 5 (merged search) | 30 of 30 |
| Real questions wrongly declined | 0 of 31 |
| Claims supported by the passage they cite | 35 of 37 |
| Answers judged correct against the source passage | 29 of 31 |
| Papers cited, on questions that name 2 or 3 papers | 9 of 11 with the planner, 3 of 11 without |

These are small numbers on a small test. Read the limitations before quoting any of them.

## How it works

### Ingestion

A staged, resumable pipeline. Each paper moves through `discovered`, `downloaded`, `parsed`, `embedded`, and the stage is stored in Postgres, so a stopped run carries on where it left off.

- **Discover.** Fetches metadata from arXiv, newest first, with the 3 second pause arXiv asks for. Storing is an upsert guarded by the paper's version, so running it again changes nothing and a newer version of a paper is picked up.
- **Download.** Streams each PDF to a temporary file, checks it really starts with `%PDF-`, then renames it, so a crash never leaves a half-written file that looks finished.
- **Parse.** Extracts text with PyMuPDF, removes arXiv's margin stamp, drops page numbers, rejoins words hyphenated across lines, and finds sections with heuristics. It drops the title block, the abstract (taken from arXiv metadata instead) and everything from the References heading onward.
- **Chunk.** Windows of about 190 words with 40 words of overlap, never crossing a section boundary. Each chunk keeps its section and starting page, so citations can say "Section, page".
- **Embed and store.** Embeds the title, section and text together with `BAAI/bge-small-en-v1.5` (384 dimensions) but stores the clean text. A paper's old chunks are replaced in one transaction, so a search never sees a half-replaced paper.
- **Failures.** A paper that fails a stage is retried, and after three attempts it is parked as `failed` with the stage and the error, so one bad PDF never blocks the run.

### Search

- **By meaning.** Cosine similarity on the embeddings, with an HNSW index.
- **By exact words.** Postgres full-text search. Query words are joined with OR, and words that appear in more than 20% of all chunks are dropped, because common words drowned out the one rare word that mattered.
- **Merging.** Reciprocal Rank Fusion over the top 20 of each list. It uses rank positions and ignores the two incompatible score scales.
- **Reranking.** A cross-encoder (`cross-encoder/ms-marco-MiniLM-L-6-v2`) rescores the merged candidates against the question.

The vector and the keyword index sit on the same row of the same table, so they cannot drift out of sync. All of it is wrapped as a LangChain retriever that returns documents with title, section, page and URL in the metadata.

### The workflow (LangGraph)

- **Check.** A small model decides whether the question is about the papers at all. It is told to lean towards letting questions through, and if the call fails the question goes through, because wrongly refusing a real question costs more than wasting a few calls.
- **Plan.** A question that names several papers or methods is split into up to three self-contained searches. A question about one thing is searched as written. If the model fails, the original question is used.
- **Search.** One search per query, merged round-robin so each query gets a share of a fixed budget of 5 passages. The budget is the same with or without the planner, so comparisons are fair. An optional setting caps how many passages one paper may supply.
- **Review.** A small model checks that the passages can answer the question. If not, it writes a better search, at most twice. After that the system stops and says it has no good answer, and does not write a confident one. If the review step itself fails, the workflow carries on with what it has.
- **Answer.** The larger model is told to use only the numbered passages and to say so when they do not contain the answer. Citation format is enforced in code, because the model drifts to its own style even when told not to.
- **Check each claim.** The answer is split into blocks and sentences. A sentence with no citation of its own borrows the citation of the next cited sentence in its block, and list items and equations share their block's citations. Each claim goes to a judge model, which returns `supported`, `partially_supported` or `unsupported`. A sentence with no citation at all, or a citation to a passage that does not exist, is caught by plain code. If the judge fails, the claim is marked `unverified` and never counted as supported.

Two language models run on Groq's free tier. `openai/gpt-oss-120b` writes answers and judges claims, and `openai/gpt-oss-20b` checks, plans and reviews. The embedding model and the reranker run on the local machine.

### API and web interface

- **API** (FastAPI): `GET /health`, `POST /ask` for a plain JSON answer, and `POST /ask/stream`, which sends a server-sent event as each workflow step finishes and then the final result. Questions are limited to 3 to 500 characters, the real error text of a failed request stays in the server log and is never sent to the browser, and CORS allows only `http://localhost:3000`.
- **Web page** (Next.js, TypeScript, Tailwind): a question box, example questions, the live step list that collapses to a one-line summary, the answer with a verification line beside each paragraph, and the sources in a margin. Model output is rendered with a Markdown renderer that never allows raw HTML, and only the page's own citation links become links. There is also a "How it works" page with the evaluation tables.

## Evaluation

Three harnesses live in this repo and can be re-run. The test questions were drafted by a model from random passages in the body of the papers (never the abstract, which is the easiest passage to find), and I checked every one against its source text. I dropped 19 of 50 drafts because the passage did not contain the answer, the PDF text was garbled, or the question was ambiguous, and I dropped one more after the PDF cleanup, which left 30.

### Finding the right passage

Number of the 30 questions where the right passage appeared at each rank, on the index after the PDF cleanup.

| method | rank 1 | in top 5 | in top 10 | MRR | right paper in top 5 | time per search |
|---|---|---|---|---|---|---|
| by meaning only | 18 | 20 | 24 | 0.636 | 27 | about 40 ms |
| by exact words only | 18 | 28 | 28 | 0.750 | 30 | about 25 ms |
| both, merged | 18 | 27 | 28 | 0.721 | 30 | about 50 ms |
| both, merged, then reranked | 24 | 28 | 30 | 0.861 | 30 | about 2.5 s on a CPU |

- Searching by exact words found the right passage far more often than searching by meaning, by 8 questions in the top 5. I expect that gap to be inflated, because the questions were written from the passages and share their exact names and numbers.
- Merging the two did not beat exact words alone. It was clearly better than meaning alone.
- The reranker puts the right passage first more often (24 against 18) and raises MRR, but it is about fifty times slower on a laptop processor. On this evidence I cannot justify that cost. It may matter more on a larger collection.
- Most remaining misses are the right paper with the wrong passage. Neighbouring passages overlap by 40 words, so the answer is often in the passage next door and still counts as a miss here.

Two tuning episodes are worth recording. Matching every query word (the Postgres default) returned nothing for natural questions, so I changed it to OR. One question then failed because common words outscored the one rare word, so I dropped words found in more than 5% of passages. That made exact-word and merged search worse by four questions, so I raised the cut-off to 20%, which recovered the lost ground and kept the fix. I tuned that setting on the same questions I report on, so treat the gain as partly fitted to this set.

### Cleaning the PDF text

Some of the PDF text was bad: arXiv's margin stamp ended up inside the text and section titles, and body lines that start with a number were mistaken for headings. I measured the index first, changed the parser, rebuilt the index, and measured again.

| measure | before | after |
|---|---|---|
| passages | 2,542 | 2,424 |
| passages containing an arXiv margin stamp | 27 | 0 |
| distinct section titles | 804 | 637 |
| titles that look wrong (an upper bound) | 143 | 56 |

I then re-ran the search comparison on the same 30 questions. The reranked pipeline was level or marginally better (right passage in the top 5: 27 before, 28 after), and the three earlier stages each lost one or two questions. By my own rule that three or more questions must move before I call it a change, none did. The cleanup made the index and the citations cleaner, and did not change what the search can find. The questions were written from the old passages, which gives the old index a slight built-in advantage.

### Whole workflow

Each of the 31 questions (30 plus the one I later dropped) and five clearly off-topic ones went through the whole system. These figures come from the index before the PDF cleanup. I re-measured the search alone afterwards and it did not change in any real way, so I did not repeat the full run, which would have used a day of free model allowance.

| measure | first run | second run |
|---|---|---|
| real questions wrongly declined | 0 of 31 | 0 of 31 |
| off-topic questions declined | 5 of 5 | 5 of 5 |
| right passage among the final five | 27 of 31 | 27 of 31 |
| right paper among the final five | 31 of 31 | 31 of 31 |
| questions that needed a new search | 1 of 31 | 1 of 31 |
| real question refused | 0 of 31 | 1 of 31 |
| answers citing the right paper | 31 of 31 | 30 of 30 |
| claims supported by their cited passage | 36 of 51 | 35 of 37 |
| uncited claims | 14 | 0 |
| answers with every claim supported | 26 of 31 | 29 of 30 |

Between the runs I fixed two things:

- **The claim checker was too literal.** Most "uncited" claims were lead-in sentences, list items and equations whose citation sat in the next block. Sharing citations across a block removed them. That improved the measuring tool, not the answers, and it makes claims coarser, so the two columns are not directly comparable.
- **A confident answer after the review step had given up.** One question, whose source passage is a garbled figure caption, used to get a confident answer with an invalid citation. It now gets an honest refusal, which is why "refused" went from 0 to 1. That is an improvement.

### Are the answers correct?

The first two harnesses check that answers are grounded and cited, not that they are right. So I added a judge that compares each saved answer with the passage its question was written from.

| measure | result |
|---|---|
| answers judged correct | 29 of 31 |
| right passage in the final evidence | 26 of 27 correct |
| right passage not in the final evidence | 3 of 4 correct |

Neither of the two misses is a language-model reasoning error. One is the honest refusal described above. The other is a correct answer that the judge marked wrong, because the PDF had lost the fraction bar in an equation and the passage read as a multiplication. I read eight of the judge's verdicts myself and agreed with seven. Three of the four answers where the right passage was not retrieved were still correct, because a neighbouring passage held the same information, which is more evidence that the passage-level search figures are strict.

### Questions that need several papers

Five questions that each name two or three papers, with the expected papers listed, run with and without the planner and with the same 5 passages of evidence.

| measure | one search | with planner |
|---|---|---|
| expected papers retrieved | 6 of 11 | 9 of 11 |
| expected papers cited in the answer | 3 of 11 | 9 of 11 |
| questions where every expected paper got 2 or more passages | 0 of 5 | 3 of 5 |
| questions refused | 3 | 0 |

Without the planner, one paper took all five passages in four of the five questions, and the retries kept narrowing the search to a single paper, so three questions ended in a refusal. The planner fixes the questions that name their papers. It does not help an open question such as "which papers evaluate agents on delivery tasks", where the planner's output failed to parse and the question was searched as written.

A cap of 3 passages per paper found all 11 expected papers instead of 9, but only through that one open question. On the single-topic set it cost one question in the top 5 (27 down to 26), and a cap of 2 cost two, so the cap ships switched off (`MAX_CHUNKS_PER_PAPER=3` turns it on). I wrote these five questions after seeing the first run fail, so they show that the mechanism works and nothing more. One of them (Hy-Memory against TEM) did not improve, because round-robin merging guarantees each query a share of the slots, not each paper.

## Known limitations

**Measurement**

- The test is small. There are 50 papers and 30 questions, so one question is worth about three percentage points, and only large differences mean anything.
- The questions were written from the passages the search retrieves from, which flatters exact-word search.
- The correctness check compares each answer with a single source passage. It cannot see questions that need several passages, and I did not run it on the multi-part questions.
- The judge is inconsistent. The same claim passed once and was flagged once, and another changed verdict between two runs on identical input. I measured its agreement with me on eight cases only. The judge and the answer writer are the same model, which may favour its own style.
- A claim is checked against the passage it cites, not against the truth. A true statement with the wrong citation is flagged, which I think is the right behaviour for this kind of tool.
- Block-level claim checking can hide one weak detail inside a larger block, and a large comparison table is judged as part of one claim.
- The question checker was tested on five obviously off-topic questions, so its false-refusal rate on hard cases is unknown. It is deliberately lenient.

**PDF text**

- PDF extraction is the weakest link. Words get glued together (`contactthat`, `andimproves`), and the model copies those into its answers. Equations and tables are flattened, and some figure captions come out as noise.
- One equation lost its fraction bar, and the judge then marked a correct answer as wrong.
- Everything after the References heading is dropped, including appendices. Section detection is heuristic and some real headings are still missed, while a few junk titles are still accepted.

**Search and workflow**

- Exact-word search uses Postgres `ts_rank`, which does not weight words by rarity. The common-word filter is a blunt stand-in for a proper function such as BM25, and its cut-off was tuned on the test set.
- The reranker is a small model trained on web text. It handled a garbled passage badly and costs seconds per search on a CPU.
- A new search after a failed review replaces a multi-part plan with one query, which can narrow the search to one part. I measured the planner on its own and left this unfixed.
- The small models' structured output fails now and then. The question checker failed twice in a row on one particular example question in my logs, and the planner failed every time on the open "which papers" question. Both fall back to simpler behaviour and the user never sees the failure, but it costs extra calls.
- The system cannot tell a paper in the collection from a work that one of them mentions. An answer to "which papers in the collection..." once described benchmarks cited inside a single paper as if they were collection papers, and the claim checker passed it, because the passages did mention them.
- Each search opens a new database connection, and the word counts behind the common-word filter use `ts_stat`, which would be too slow at millions of passages. Ingestion assumes a single worker.

**Operations**

- It is slow. A question takes from a few seconds to under a minute. The first question after the container starts took about three minutes on my connection, while the embedding and reranking models downloaded.
- Groq's free tier limits tokens per minute and per day, and my own test runs hit those limits several times. Full evaluations need a budget, and the evaluation scripts resume where they stopped for that reason.
- The API has no authentication and no rate limiting. That is fine on a local machine and not fine on a public one.
- Developed and tested on Windows with Python 3.12 only.

## Not built, and what I would do with a budget

The first plan went further than what exists. Not done: scaling to tens of thousands of papers (the full collection would not fit on a free hosted database, and the vector index would need rebuilding after a bulk load), a container for the web page, tracing with LangSmith, a CI check that fails on search regressions, and claim-level checking of table rows.

There is no public demo, because Groq's free allowance is small and one curious visitor could use up a day of it, after which the demo would stop working for everyone. With a budget I would host it behind a per-visitor rate limit and a daily spending cap, replace the exact-word ranking with BM25, parse equations and tables properly, and re-run the whole-answer evaluation on the cleaned index.

## Run it

Requires Docker, Python 3.12, Node.js and a free Groq API key. Commands are for PowerShell. On macOS or Linux, the only difference is activating the environment with `source .venv/bin/activate`.

**1. Configuration.** Copy `.env.example` to `.env` and put your Groq key in it:

```
DATABASE_URL=postgresql://arxiv:arxiv@localhost:5432/arxiv
GROQ_API_KEY=your_key_here
```

**2. Start the database.** The schema is created the first time it starts.

```
docker compose up -d db
```

**3. Ingest some papers.** This runs on your machine and not in Docker. Downloads take about three seconds per paper by design.

```
python -m venv .venv
.venv\Scripts\activate
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt

python -m arxiv_assistant.discover --limit 50
python -m arxiv_assistant.download --limit 50
python -m arxiv_assistant.process --limit 50
```

The CPU-only PyTorch line comes first, because otherwise `sentence-transformers` pulls in the full GPU toolkit.

**4. Start the API.** Either in a container or directly.

```
docker compose up -d --build api
```

or, with the environment active:

```
python -m uvicorn arxiv_assistant.api:app
```

The first build takes several minutes, mostly PyTorch. The first question after a start is slow while the search models download, and the container keeps them in a volume afterwards. Check it at `http://127.0.0.1:8000/health`, and try it at `http://127.0.0.1:8000/docs`.

**5. Start the web page.**

```
cd web
npm install
```

Create `web/.env.local` containing `NEXT_PUBLIC_API_URL=http://127.0.0.1:8000`, then:

```
npm run dev
```

Open `http://localhost:3000`. Use `localhost`, because the API only allows that origin.

**Settings.** Environment variables read by `arxiv_assistant/config.py`: `USE_PLANNER` (default true), `MAX_CHUNKS_PER_PAPER` (default 0, no cap), `MAX_RETRIES`, `LLM_MODEL`, `GRADER_MODEL`, `JUDGE_MODEL`, `EMBED_MODEL` and `RERANK_MODEL`.

**Reproducing the evaluation.** The files in `eval/` were built against my 50 papers. The arXiv listing is newest first, so a fresh ingest gets a different set, and the gold questions will not match it. To re-run the evaluation you would draft new questions with `make_gold.py` and review them yourself.

```
python -m arxiv_assistant.eval_retrieval
python -m arxiv_assistant.eval_answers
python -m arxiv_assistant.eval_correctness
python -m arxiv_assistant.eval_multi --tag mytest
python -m arxiv_assistant.eval_multi_retrieval --cap 3
```

## Layout

```
arxiv_assistant/
  config.py              settings read from .env
  db.py                  database connection
  arxiv_client.py        fetch paper metadata
  discover.py            store metadata (idempotent, version aware)
  download.py            fetch PDFs
  parse.py               PDF text to cleaned sections
  chunk.py               sections to overlapping chunks
  embed.py               local embedding model
  process.py             parse, chunk, embed, store
  search.py              search by meaning, by words, and merging
  rerank.py              cross-encoder reranker
  retriever.py           LangChain retriever
  llm.py                 model access, retry on rate limits
  planner.py             split multi-part questions
  verify.py              claim splitting and judging
  graph.py               the LangGraph workflow
  api.py                 FastAPI service, including the streaming endpoint
  make_gold.py, clean_gold.py, remap_gold.py, make_multi.py
  eval_retrieval.py, eval_answers.py, eval_correctness.py
  eval_multi.py, eval_multi_retrieval.py, eval_cap_gold.py, compare_retrieval.py
  diagnose_index.py, dry_run_parse.py
web/                     Next.js page and the "How it works" page
db/init.sql              schema
eval/                    test questions and saved results
Dockerfile, docker-compose.yml
```

## Stack

Python 3.12, PostgreSQL 16 with pgvector, psycopg, PyMuPDF, sentence-transformers (`bge-small-en-v1.5` embeddings and a MiniLM cross-encoder reranker), LangChain core, LangGraph, langchain-groq with `openai/gpt-oss-120b` and `openai/gpt-oss-20b`, FastAPI, Next.js with TypeScript and Tailwind, and Docker Compose.