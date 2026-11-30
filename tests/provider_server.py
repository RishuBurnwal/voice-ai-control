"""A real, minimal backend for the browser-side provider integration test.

Runs on its own port and serves only the provider-configuration routes, against a throwaway
`.env`. The test needs a server that really checks the bearer token and really refuses to
echo a secret back; a mocked route cannot demonstrate either, because a mock would be
asserting against its own stub rather than against the code under test.
"""

from __future__ import annotations

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.config import Settings  # noqa: E402
from backend.llm_profiles import create_model_router  # noqa: E402
from backend.provider_settings import create_provider_router  # noqa: E402

PORT = 8766
ADMIN_TOKEN = "synthetic-browser-admin"


def build_app(env_file: Path) -> FastAPI:
    settings = Settings(
        _env_file=None,
        database_url="postgresql://test:test@127.0.0.1:5432/none",
        admin_api_token=ADMIN_TOKEN,
        telephony_provider="voipms",
    )
    app = FastAPI()
    # The dashboard is served from a different origin during the test, so the browser sends
    # a preflight for the authorized POST.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )
    app.include_router(create_provider_router(settings, env_file))
    app.include_router(create_model_router(settings, env_file))

    @app.get("/api/admin/token")
    def synthetic_token():
        return {"token": ADMIN_TOKEN, "source": "env"}

    # Synthetic vendor endpoints exercise wire protocols without real accounts or inference.
    @app.get("/v1/models")
    def models():
        return {"object": "list", "data": [{"id": "synthetic-model"}, {"id": "synthetic-model-mini"}]}

    @app.post("/v1/chat/completions")
    def chat():
        return {"choices": [{"message": {"content": "Connection verified."}}]}

    @app.post("/v1/messages")
    def messages():
        return {"content": [{"type": "text", "text": "Connection verified."}]}

    @app.post("/v1/responses")
    def responses():
        return {"output": [{"type": "message", "content": [{"type": "output_text", "text": "Connection verified."}]}]}

    return app


if __name__ == "__main__":
    with TemporaryDirectory(prefix="ivr-provider-test-") as folder:
        env_file = Path(folder) / ".env"
        env_file.write_text("OTHER=preserved\n", encoding="utf-8")
        uvicorn.run(build_app(env_file), host="127.0.0.1", port=PORT, log_level="warning")
