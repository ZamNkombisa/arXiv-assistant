import json
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .graph import build_graph
from .llm import short_error

_state: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    _state["graph"] = build_graph()
    yield


app = FastAPI(title="arxiv-assistant", lifespan=lifespan)

# The Next.js dev server runs on port 3000, so the browser needs permission to call this API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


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


def build_response(result: dict) -> AskResponse:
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


def describe(node: str, update: dict) -> str:
    """A short human-readable line for each workflow step."""
    if node == "route":
        return "in scope" if update.get("in_scope") else "out of scope, declining"
    if node == "plan":
        n = len(update.get("queries", []))
        return f"{n} search quer{'y' if n == 1 else 'ies'}"
    if node == "retrieve":
        return f"{len(update.get('documents', []))} chunks retrieved"
    if node == "grade":
        return "sources are good enough" if update.get("relevant") else "sources not good enough"
    if node == "rewrite":
        return f"trying again with: {update.get('query', '')}"
    if node == "give_up":
        return "no good answer found"
    if node == "verify":
        results = update.get("verification", [])
        ok = sum(1 for r in results if r.status == "supported")
        return f"{ok} of {len(results)} claims supported"
    return ""


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse)
def ask(req: AskRequest) -> AskResponse:
    result = _state["graph"].invoke({"question": req.question.strip()})
    return build_response(result)


@app.post("/ask/stream")
def ask_stream(req: AskRequest) -> StreamingResponse:
    def events():
        final: dict = {}
        try:
            for chunk in _state["graph"].stream({"question": req.question.strip()}, stream_mode="updates"):
                for node, update in chunk.items():
                    final.update(update)
                    yield sse("step", {"node": node, "detail": describe(node, update)})
            yield sse("result", build_response(final).model_dump())
        except Exception as e:
            print(f"[api] request failed: {short_error(e)}")  # the real error stays on the server
            yield sse("error", {"message": "Something went wrong while answering. Please try again."})


            if node == "answer":
              return "answer drafted, checking claims next"
            if node == "decline":
             return "question declined"

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )