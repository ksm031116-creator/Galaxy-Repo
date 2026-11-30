"""api 진입점: python -m app.adapters.inbound.http"""
import os

import uvicorn

from app.adapters.inbound.http.app import create_app
from app.bootstrap.container import build_container
from app.bootstrap.settings import load_settings


def main() -> None:
    container = build_container(load_settings(os.environ))
    uvicorn.run(create_app(container), host="0.0.0.0", port=8000, log_level="info")


if __name__ == "__main__":
    main()
