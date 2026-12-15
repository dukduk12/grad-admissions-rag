"""Small HTTP adapter shared by the Streamlit pages."""

import os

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
