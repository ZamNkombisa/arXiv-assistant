# arxiv-assistant

An agentic RAG research assistant over recent arXiv papers. It answers questions with citations, checks each citation against its source, and says so when the collection does not contain an answer.

This is a portfolio project, and it is small on purpose: 50 recent papers from `cs.IR` and `cs.CL`, about 2,500 chunks. I built it to learn LangChain and LangGraph and to find out where a retrieval system actually breaks, so a large part of this README is about measurement and limitations, not features. Everything below was run on the real data. Nothing here has been tested at the scale originally planned (tens of thousands of papers).

## What it does

You ask a question. The system decides whether it is about the papers at all, splits multi-part questions into separate searches, retrieves evidence with hybrid search and a reranker, checks that the evidence is good enough (rewriting the search if not), writes a cited answer, and then verifies every claim against the sources it cites.

```
question
  -> route ---- out of scope ---------------------------> polite decline
  -> plan (1 to 3 search queries)
  -> retrieve (hybrid search + rerank, one search per query, merged)
  -> grade ---- not relevant, retries left --> rewrite --> retrieve
            \-- not relevant, no retries left ----------> honest "no good answer"
  -> answer (cited, [1] [2] style)
  -> verify (each claim checked against its cited sources)
```

## Results at a glance

Measured on 31 reviewed questions over 50 papers. Counts are out of 31 unless stated.

| | |
|---|---|
| Right chunk in the top 5 (hybrid search, no reranker) | 28 |
| Right chunk ranked first (hybrid + rerank vs hybrid) | 24 vs 20 |
| Right paper in the top 5 (hybrid and hybrid + rerank) | 31 |
| In-scope questions wrongly declined by the router | 0 |
| Obviously off-topic questions declined (5 tried) | 5 |
| Claims supported by their cited sources | 35 of 37 |
| Multi-part questions with every expected paper cited (5 questions) | planner 9 of 11 papers, single search 3 of 11 |

Read these with the caveats in the limitations section. The test set is small, and I wrote its questions from the same passages the system retrieves from.

## How it works

### Ingestion

A staged, resumable pipeline. Each paper moves through `discovered`, `downloaded`, `parsed`, `embedded`, and the stage is stored in Postgres, so a stopped run picks up where it left off.

- **Discover.** Fetches metadata from arXiv, newest first, with the 3 second pause arXiv asks for. Storing is an upsert guarded by the paper's version: running it again changes nothing, and a newer version of a paper resets it so it is re-processed.
- **Download.** Streams each PDF to a `.part` file, checks it really starts with `%PDF-`, then renames it. A crash never leaves a half-written file that looks finished.
- **Parse.** Extracts text with PyMuPDF, drops page numbers, rejoins words hyphenated across lines, and detects sections with heuristics (known headings plus numbered headings). It drops the title and author block, the abstract (taken from arXiv metadata instead), and everything from the References heading onward.
- **Chunk.** Sliding windows of about 190 words with 40 words of overlap, never crossing a section boundary. Each chunk keeps its section and starting page, so answers can cite "Section, page".
- **Embed and store.** Embeds `title. section. text` with `BAAI/bge-small-en-v1.5` (384 dimensions), but stores the clean text. A paper's old chunks are deleted and the new ones inserted in one transaction, so searches never see a half-replaced paper.
- **Failures.** A paper that fails a stage is retried; after three attempts it is parked as `failed` with the stage and the error, and one bad PDF never blocks the run.

### Search

- **Dense.** Cosine similarity on the embeddings, with an HNSW index.
- **Keyword.** Postgres full-text search. Query words are joined with OR, and words that appear in more than 20% of all chunks are dropped, because common words drowned out the one rare word that mattered in at least one test question.
- **Fusion.** Reciprocal Rank Fusion over the top 20 of each list, which uses rank positions and ignores the two incompatible score scales.
- **Rerank.** A cross-encoder (`cross-encoder/ms-marco-MiniLM-L-6-v2`) rescores the fused candidates against the question.

The vector column and the keyword column live on the same row of the same table, so the two indexes cannot drift out of sync. The whole thing is exposed as a LangChain retriever that returns `Document` objects with title, section, page and URL in the metadata.

### The workflow (LangGraph)

- **Router.** A small model decides whether the question is about the collection. It is told to lean towards letting questions through, and if the call fails it lets the question through, because wrongly refusing a real question costs more than wasting a few calls on an off-topic one.
- **Planner.** Splits a question that names several papers or methods into up to three self-contained search queries. A question about one thing is returned unchanged. It falls back to the original question if the model fails.
- **Retrieve.** One search per query, merged round-robin so each query gets a share of a fixed budget of 5 chunks. The budget is the same with or without the planner, so comparisons are fair.
- **Grader.** A small model checks whether the evidence can actually answer the question. If not, it writes a better search query, up to two retries. After that the workflow stops and says it has no good answer instead of writing a confident one. If the grader itself fails, the workflow carries on with what it has.
- **Answer.** The answer model is told to use only the numbered sources and to say so when they do not contain the answer. Citation format is enforced in code, because the model drifts to its own style even when told not to.
- **Verifier.** Splits the answer into claims, each tied to the sources it cites. An uncited sentence inherits the citations of the next cited sentence in the same block, and list lines and equations share their block's citations. Each claim goes to a judge model, which returns `supported`, `partially_supported` or `unsupported`. Uncited claims and citations to sources that do not exist are caught in plain code. If the judge fails, the claim is marked `unverified` and never counted as supported. The verifier currently reports and does not edit the answer.

Models: `openai/gpt-oss-120b` writes answers and judges claims; `openai/gpt-oss-20b` routes, grades and plans. Both run on Groq's free tier.

## Evaluation

All three harnesses are in this repo and can be re-run. Gold questions were generated by a model from random body passages (never the abstract, which is the easiest chunk to find), then reviewed by me against their source text. I dropped 19 of 50 for being unanswerable from the passage, garbled by PDF extraction, or ambiguous, which left 31.

### Retrieval

Does each method return the chunk the question was written from?

| method | rank 1 | in top 5 | in top 10 | MRR | right paper in top 5 | time per query |
|---|---|---|---|---|---|---|
| dense | 18 | 20 | 26 | 0.624 | 30 | about 30 ms |
| keyword | 20 | 30 | 30 | 0.775 | 30 | about 17 ms |
| hybrid (RRF) | 20 | 28 | 30 | 0.751 | 31 | about 44 ms |
| hybrid + rerank | 24 | 27 | 30 | 0.822 | 31 | 2 to 4 seconds on CPU |

What I take from it, and what I don't:

- Keyword search beat dense search at finding the exact chunk, by 10 questions out of 31. I expect that gap to be inflated, because the questions were generated from the chunk text and share its exact names and numbers.
- Hybrid did not beat keyword search on this set. It was clearly better than dense, and about equal to keyword.
- The reranker puts the right chunk first more often (24 against 20) and raises MRR, but it did not improve the top 5 (27 against 28 for hybrid), it lost one correct chunk entirely, and it costs roughly 50 times more time per query. On this evidence I cannot justify its latency, and it may matter more on a larger corpus.
- Most remaining misses are the right paper with the wrong chunk. Neighbouring chunks overlap by 40 words, so some of those "misses" are really the same text in the adjacent chunk.

Two tuning episodes are worth recording. Matching all query words (the Postgres default) returned nothing for natural-language questions, so I changed it to OR. One question then failed because common words outscored the one rare word, so I dropped words found in more than 5% of chunks. That made keyword and hybrid search worse by four questions. Raising the cut-off to 20% recovered the lost ground and kept the fix. I tuned that setting on the same 31 questions I report on, so treat the gain as partly fitted to this set.

### Full workflow

Each of the 31 questions plus 5 clearly off-topic ones was run through the whole graph. The second column is after two fixes to the measuring and the give-up path (below).

| measure | first run | second run |
|---|---|---|
| in-scope questions wrongly declined | 0 of 31 | 0 of 31 |
| off-topic questions declined | 5 of 5 | 5 of 5 |
| right chunk in the final 5 | 27 of 31 | 27 of 31 |
| right paper in the final 5 | 31 of 31 | 31 of 31 |
| questions that needed a search rewrite | 1 of 31 | 1 of 31 |
| in-scope question refused | 0 of 31 | 1 of 31 |
| answers citing the right paper | 31 of 31 | 30 of 30 |
| claims supported | 36 of 51 | 35 of 37 |
| uncited claims | 14 | 0 |
| answers with every claim supported | 26 of 31 | 29 of 30 |

The two fixes between the runs:

- **The verifier was too literal.** Most "uncited" claims were lead-in sentences, list items and equations whose citation sat in the next block. Sharing citations across a block removed them. This improved the measuring tool, not the answers, and it also means claims are now coarser, so the two columns are not directly comparable.
- **A confident answer after the grader had given up.** One question (q026, whose source passage is a garbled figure caption) used to get a confident answer with an invalid citation. It now gets an honest refusal. That is why "refused although in scope" went from 0 to 1, and it is an improvement.

The average question takes about 16 seconds end to end.

### Multi-part questions

Five questions that each ask about two or three named papers, with the expected papers listed, run with and without the planner and the same 5-chunk evidence budget.

| measure | single search | with planner |
|---|---|---|
| expected papers retrieved | 6 of 11 | 9 of 11 |
| expected papers cited in the answer | 3 of 11 | 9 of 11 |
| questions where every expected paper got 2 or more chunks | 0 of 5 | 3 of 5 |
| questions refused | 3 | 0 |

Without the planner, one paper took all five slots in four of the five questions, and the grader's rewrites kept narrowing to a single paper, so three questions ended in a refusal. The planner fixes the questions that name their papers. It does not help the open question that names none ("which papers evaluate agents on delivery tasks"), where it correctly leaves the question alone and the result matches the baseline. One question (Hy-Memory against TEM) did not improve, because round-robin merging guarantees each query a share of the slots, not each paper.

This is five questions that I wrote after seeing the baseline fail. It shows the mechanism works. It does not show the planner generalises.

## Known limitations

**Measurement**

- The corpus is 50 papers and the gold set is 31 questions, so one question is worth about three percentage points. Only large differences mean anything.
- Questions were generated from the passages being retrieved, which flatters keyword search. I reworded none of them beyond dropping bad ones.
- Nothing measures whether an answer is correct. I check that answers are grounded and cited, not that they are right. A reference-answer judge is the obvious next step.
- The judge is inconsistent. The same answer passed once and was flagged once on a claim whose detail came from an uncited source, and another claim changed verdict between two runs on identical input. I have not measured its agreement with human labels, so the "claims supported" figure should be read loosely.
- The verifier checks claims against the sources they cite, not against the truth. A true statement with the wrong citation is flagged, which I think is the right behaviour for this kind of tool.
- Block-level claim checking can hide one weak detail inside a larger block, and a large comparison table passed as part of one claim.
- The router was tested on five obvious off-topic questions and one in-scope borderline case, so its false-refusal rate on hard cases is unknown. It is deliberately lenient.

**Parsing**

- PDF extraction is the weakest link. I saw words glued together (`andimproves`), arXiv's margin stamp attached to section titles (`INTRODUCTIONarXiv:...`), two-column text mistaken for headings, and equations and tables flattened. One equation lost its fraction bar, and the judge then flagged a correct answer as contradicting its source.
- Everything after the References heading is dropped, which also drops appendices. In at least one paper the heading was not recognised and a reference list ended up in the index.
- Section detection is heuristic and will mislabel some papers.

**Search and workflow**

- Keyword ranking uses Postgres `ts_rank`, which does not weight words by rarity. The common-word filter is a blunt stand-in for a proper function such as BM25, and its threshold was tuned on the test set.
- The reranker is a small model trained on web passages. It handled a garbled chunk badly and costs 2 to 4 seconds per query on a CPU.
- A grader rewrite replaces a multi-part plan with a single query, which can narrow the search to one part. I measured the planner on its own and left this unfixed.
- The planner's structured output fails intermittently on the small model and falls back to a single search, so it sometimes silently behaves like the baseline.
- The sentence splitter is punctuation-based and will occasionally cut at abbreviations.
- Each retrieval opens a new database connection, and word-frequency counts for the keyword filter are computed with `ts_stat`, which would be too slow at millions of chunks.

**Operations**

- Groq's free tier limits tokens per minute and per day. It interrupted several evaluation runs, so full evaluations need a budget, and the runs are resumable for that reason.
- Ingestion assumes a single worker.
- Developed and tested on Windows with Python 3.12 only.

## Not built yet

The original plan went further than what exists. Not done: scaling to tens of thousands of papers (the full corpus would not fit on free hosted Postgres tiers, and the vector index would need to be rebuilt after bulk loading), a FastAPI service with streamed progress, a web interface that shows the workflow steps, tracing with LangSmith, a CI check that fails on retrieval regressions, a per-paper cap in the merge step, and claim-level checking of table rows.

## Run it

Requires Docker, Python 3.12, and a free Groq API key.

```
docker compose up -d db

python -m venv .venv
.venv\Scripts\activate            # on macOS or Linux: source .venv/bin/activate
pip install -r requirements.txt
```

Create a `.env` file in the project root:

```
DATABASE_URL=postgresql://arxiv:arxiv@localhost:5432/arxiv
GROQ_API_KEY=your_key_here
```

Ingest 50 papers, one command at a time (downloads take about three seconds per paper by design):

```
python -m arxiv_assistant.discover --limit 50
python -m arxiv_assistant.download --limit 50
python -m arxiv_assistant.process --limit 50
```

Ask something:

```
python -m arxiv_assistant.search "how do language models handle long documents" --rerank
python -m arxiv_assistant.graph "what does the FDE-Gym score penalise"
```

The papers you get depend on what arXiv has published most recently, so your corpus will differ from mine and the questions in `eval/` will not all apply to it. To reproduce the evaluation, use the files in `eval/`, which were built against my 50 papers.

```
python -m arxiv_assistant.eval_retrieval
python -m arxiv_assistant.eval_answers
python -m arxiv_assistant.make_multi
python -m arxiv_assistant.eval_multi --tag mytest
```

`make_gold.py` drafts new gold questions from your own corpus, and `clean_gold.py` contains the list of question ids I dropped after review, so it only makes sense for my draft file.

## Layout

```
arxiv_assistant/
  config.py          settings read from .env
  db.py              database connection
  arxiv_client.py    fetch paper metadata
  discover.py        store metadata (idempotent, version aware)
  download.py        fetch PDFs
  parse.py           PDF text to cleaned sections
  chunk.py           sections to overlapping chunks
  embed.py           local embedding model
  process.py         parse, chunk, embed, store
  search.py          dense, keyword, fusion
  rerank.py          cross-encoder reranker
  retriever.py       LangChain retriever
  llm.py             model access, retry on rate limits
  planner.py         split multi-part questions
  verify.py          claim splitting and judging
  graph.py           the LangGraph workflow
  make_gold.py, clean_gold.py, make_multi.py
  eval_retrieval.py, eval_answers.py, eval_multi.py
db/init.sql          schema
eval/                gold questions and saved results
```

## Stack

Python 3.12, PostgreSQL 16 with pgvector, psycopg, the `arxiv` client, httpx, PyMuPDF, sentence-transformers (`bge-small-en-v1.5` embeddings, MiniLM cross-encoder reranker), LangChain core, LangGraph, langchain-groq, and Docker Compose.