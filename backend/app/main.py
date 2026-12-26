"""Application entry point. Offline seed commands only use DatabasePaths."""

from fastapi import FastAPI

from .config import Settings


def create_app() -> FastAPI:
    app = FastAPI(title="Prodify Newspaper")
    app.state.settings = Settings()
    return app


app = create_app()
