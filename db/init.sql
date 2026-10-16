CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE papers (
  arxiv_id     text PRIMARY KEY,
  version      integer NOT NULL,
  title        text NOT NULL,
  authors      text[] NOT NULL DEFAULT '{}',
  abstract     text NOT NULL,
  categories   text[] NOT NULL DEFAULT '{}',
  published    timestamptz NOT NULL,
  updated      timestamptz NOT NULL,
  pdf_url      text NOT NULL,
  state        text NOT NULL DEFAULT 'discovered'
               CHECK (state IN ('discovered', 'downloaded', 'parsed', 'embedded', 'failed')),
  failed_stage text,
  attempts     integer NOT NULL DEFAULT 0,
  last_error   text,
  created_at   timestamptz NOT NULL DEFAULT now(),
  updated_at   timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX papers_state_idx      ON papers (state);
CREATE INDEX papers_published_idx  ON papers (published DESC);
CREATE INDEX papers_categories_idx ON papers USING gin (categories);

CREATE TABLE chunks (
  id          bigserial PRIMARY KEY,
  arxiv_id    text NOT NULL REFERENCES papers(arxiv_id) ON DELETE CASCADE,
  version     integer NOT NULL,
  chunk_index integer NOT NULL,
  section     text NOT NULL,
  page        integer NOT NULL,
  text        text NOT NULL,
  n_words     integer NOT NULL,
  embedding   vector(384) NOT NULL,
  tsv         tsvector GENERATED ALWAYS AS (to_tsvector('english', text)) STORED,
  UNIQUE (arxiv_id, chunk_index)
);

CREATE INDEX chunks_tsv_idx ON chunks USING gin (tsv);
CREATE INDEX chunks_embedding_idx ON chunks USING hnsw (embedding vector_cosine_ops);