"""The local web app. It listens on localhost only."""

from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from starlette.middleware.base import RequestResponseEndpoint
from starlette.middleware.trustedhost import TrustedHostMiddleware

from recall import paths
from recall.api import ask, deps, views
from recall.api import schemas as S
from recall.api.routes import recalls, results, review
from recall.db import store

WEB = paths.ROOT / "web" / "dist"


def create_app(state: deps.State | None = None, web: Path = WEB) -> FastAPI:
    app = FastAPI(title="Answer Recall", version="0.1.0")
    app.state.shared = state or deps.State()
    # Stops another site's page from reaching the server through a DNS trick.
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
    )

    @app.middleware("http")
    async def same_site_writes(request: Request, call_next: RequestResponseEndpoint) -> Response:
        # A header a cross-site form cannot set, and no CORS headers are ever sent.
        if (
            request.method not in ("GET", "HEAD", "OPTIONS")
            and request.headers.get("x-recall") != "1"
        ):
            return JSONResponse({"detail": "missing X-Recall header"}, status_code=403)
        return await call_next(request)

    @app.exception_handler(KeyError)
    @app.exception_handler(FileNotFoundError)
    async def not_found(_: Request, error: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(error).strip("'\"")}, status_code=404)

    @app.get("/api/meta", response_model=S.Meta)
    def meta(shared: deps.Shared) -> S.Meta:
        models = paths.read_config("models.yaml")
        problem = "Live asking is off in the demo." if deps.is_demo() else shared.live_problem()
        rows = shared.db().execute("SELECT id, as_of FROM snapshot ORDER BY position")
        snapshots = [S.Snapshot(id=r[0], as_of=r[1]) for r in rows] or [
            S.Snapshot(id=s["id"], as_of=s["as_of"])
            for s in paths.read_config("corpus.yaml")["snapshots"]
        ]
        return S.Meta(
            demo=deps.is_demo(),
            snapshots=snapshots,
            live=S.Live(available=problem is None, model=models["local"]["model"], reason=problem),
            published_model=models["answer"]["model"],
        )

    @app.get("/api/saved", response_model=S.Saved)
    def saved() -> S.Saved:
        config = paths.read_config("corpus.yaml")
        return views.saved({s["id"]: s["as_of"] for s in config["snapshots"]})

    @app.post("/api/ask")
    def post_ask(body: S.AskRequest, shared: deps.Shared) -> Response:
        problem = "Live asking is off in the demo." if deps.is_demo() else shared.live_problem()
        if problem:
            return JSONResponse({"detail": problem}, status_code=503)
        question = body.question.strip()
        if not 3 <= len(question) <= 500:
            return JSONResponse({"detail": "Ask a question of 3 to 500 characters."}, 422)
        if body.snapshot not in store.snapshot_ids(shared.db()):
            return JSONResponse({"detail": f"There is no snapshot {body.snapshot}."}, 422)
        events = ask.stream(question, body.snapshot, shared.llm(), shared.searcher())
        return StreamingResponse(events, media_type="text/event-stream")

    app.include_router(results.router)
    app.include_router(recalls.router)
    app.include_router(review.router)

    @app.get("/{path:path}", include_in_schema=False)
    def page(path: str) -> Response:
        """The built UI, with every unknown page path served by its index."""
        if path.startswith("api/"):
            return JSONResponse({"detail": "no such endpoint"}, status_code=404)
        wanted = (web / path).resolve()
        if path and wanted.is_file() and wanted.is_relative_to(web.resolve()):
            return FileResponse(wanted)
        if (web / "index.html").is_file():
            return FileResponse(web / "index.html")
        return JSONResponse({"detail": "The UI is not built. Run `make web`."}, status_code=404)

    return app
