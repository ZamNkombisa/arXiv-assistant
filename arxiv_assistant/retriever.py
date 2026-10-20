from langchain_core.callbacks import CallbackManagerForRetrieverRun
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever

from .db import connect
from .rerank import rerank
from .search import hybrid_search


def to_document(row: dict) -> Document:
    """Convert one search result into a LangChain Document, keeping citation info in metadata."""
    return Document(
        page_content=row["text"],
        metadata={
            "chunk_id": row["id"],
            "arxiv_id": row["arxiv_id"],
            "title": row["title"],
            "section": row["section"],
            "page": row["page"],
            "url": f"https://arxiv.org/abs/{row['arxiv_id']}",
            "score": row.get("rerank_score", row["score"]),
        },
    )


class ArxivRetriever(BaseRetriever):
    """Hybrid search (dense + keyword, fused with RRF), optionally reranked."""

    k: int = 5
    candidates: int = 20
    use_rerank: bool = True

    def _get_relevant_documents(
        self, query: str, *, run_manager: CallbackManagerForRetrieverRun
    ) -> list[Document]:
        with connect() as conn:
            fused = hybrid_search(conn, query, limit=self.candidates, candidates=self.candidates)

        rows = rerank(query, fused, self.k) if self.use_rerank else fused[: self.k]
        return [to_document(row) for row in rows]


if __name__ == "__main__":
    import sys

    retriever = ArxivRetriever(k=3)
    docs = retriever.invoke(sys.argv[1])

    for doc in docs:
        m = doc.metadata
        print(f"\n[{m['score']:.3f}] {m['title']}")
        print(f"   {m['section']} | page {m['page']} | {m['url']}")
        print(f"   {doc.page_content[:150]}...")

    print("\nfull metadata of the first document:")
    print(docs[0].metadata)