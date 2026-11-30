"""Run Cairn: `python -m cairn` (honours CAIRN_HOST / CAIRN_PORT)."""

import os

import uvicorn

from .app import create_app

uvicorn.run(
    create_app(),
    host=os.environ.get("CAIRN_HOST", "127.0.0.1"),
    port=int(os.environ.get("CAIRN_PORT", "8000")),
)
