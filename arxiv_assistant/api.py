from contextlib import asynccontextmanager

from fastapi import FastAPI
from pydantic import BaseModel, Field

from .graph import build_graph

_state: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    _state["graph"] = build_graph()
    yield


app = FastAPI(title="arxiv-assistant", lifespan=lifespan)


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)


class Source(BaseModel):
    number: int
    title: str
    section: str
    page: int
    url: str
    text: str


class ClaimCheck(BaseModel):
    text: str
    status: str
    reason: str
    cited: list[int]


class AskResponse(BaseModel):
    answer: str
    in_scope: bool
    queries: list[str]
    retries: int
    sources: list[Source]
    claims: list[ClaimCheck]


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse)
def ask(req: AskRequest) -> AskResponse:
    result = _state["graph"].invoke({"question": req.question.strip()})

    sources = [
        Source(
            number=i,
            title=d.metadata["title"],
            section=d.metadata["section"],
            page=d.metadata["page"],
            url=d.metadata["url"],
            text=d.page_content,
        )
        for i, d in enumerate(result.get("documents", []), start=1)
    ]
    claims = [
        ClaimCheck(text=r.claim.text, status=r.status, reason=r.reason, cited=r.claim.cited)
        for r in result.get("verification", [])
    ]
    return AskResponse(
        answer=result["answer"],
        in_scope=result.get("in_scope", True),
        queries=result.get("queries", []),
        retries=result.get("retries", 0),
        sources=sources,
        claims=claims,
    )