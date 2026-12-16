"""Small HTTP adapter shared by the Streamlit pages."""

import os
import json

import requests


BASE_URL = os.getenv("BACKEND_URL", "http://backend:8000").rstrip("/")


def get(path, *, params=None, timeout=15):
    response = requests.get(f"{BASE_URL}{path}", params=params, timeout=timeout)
    response.raise_for_status()
    return response.json()


def post(path, payload, *, timeout=30):
    response = requests.post(f"{BASE_URL}{path}", json=payload, timeout=timeout)
    response.raise_for_status()
    return response.json()


def stream_chat(payload):
    """Yield live progress and the final /chat-shaped result."""
    with requests.post(f"{BASE_URL}/chat/stream", json=payload, stream=True, timeout=(10, 300)) as response:
        response.raise_for_status()
        for line in response.iter_lines(chunk_size=1, decode_unicode=True):
            if line and line.startswith("data: "):
                yield json.loads(line[6:])
            elif line == ": working":
                yield {"event": "heartbeat"}
