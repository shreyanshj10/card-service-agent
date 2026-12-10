"""HTTP application. Serves the API and, when it has been built, the UI."""

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from card_agent.api import chat, staff
from card_agent.container import Container, build_container


def create_app(container: Container | None = None) -> FastAPI:
    container = container or build_container()
    settings = container.settings
    app = FastAPI(title="Card service agent", version="0.1.0")
    app.state.container = container

    @app.get("/api/health", tags=["health"])
    def health() -> dict:
        return {
            "status": "ok",
            "model_configured": container.model_configured,
            "models": [settings.primary_model, *settings.fallback_models],
            "prompt_version": container.prompt.version,
            "as_of_date": settings.as_of_date.isoformat(),
            "retrieval_mode": container.retriever.mode,
            "tools": container.tool_names,
            "demo_mode": settings.demo_mode,
        }

    app.include_router(chat.router)
    if settings.demo_mode:
        app.include_router(staff.router)
    if settings.frontend_dist.is_dir():
        app.mount("/", StaticFiles(directory=settings.frontend_dist, html=True), name="ui")
    return app
