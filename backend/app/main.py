from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import admin, dashboard, diagnostics, index, ingest, jobs


def create_app() -> FastAPI:
    app = FastAPI(title="semantic-eval-pipeline")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    app.include_router(ingest.router)
    app.include_router(index.router)
    app.include_router(diagnostics.router)
    app.include_router(dashboard.router)
    app.include_router(jobs.router)
    app.include_router(admin.router)
    return app


app = create_app()
