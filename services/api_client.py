"""HTTP client wrapper for the FastAPI backend."""

import base64
import json
import httpx
from typing import Generator

from config.settings import ui_api_settings


UI_URL = ui_api_settings.api_base_url
TIMEOUT = ui_api_settings.API_REQUEST_TIMEOUT_SECONDS


def check_health() -> bool:
    """Return True if backend is reachable."""
    try:
        r = httpx.get(f"{UI_URL}/health", timeout=5)
        return r.status_code == 200
    except Exception:
        return False


def post_agent(question: str, thread_id: str, include_steps: bool = False) -> dict:
    """Call POST /agent and return the JSON response.

    Returns:
        {"answer": str, "steps": list[dict]}
    Raises:
        httpx.HTTPStatusError on 4xx/5xx
    """
    r = httpx.post(
        f"{UI_URL}/agent",
        json={
            "question": question,
            "thread_id": thread_id,
            "include_steps": include_steps,
        },
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    return r.json()


def stream_agent(
    question: str,
    thread_id: str,
    include_steps: bool = False,
) -> Generator[dict, None, None]:
    """Call POST /agent-stream and yield parsed SSE event dicts.

    Yields dicts with key ``type``:
    - ``{"type": "token",  "content": "...", "agent": "..."}``
    - ``{"type": "step",   "status": "...", "agent": "...", "tool": "...", "content": "..."}``
    - ``{"type": "done",   "answer": "...", "time_response": 1.23}``
    - ``{"type": "error",  "detail": "..."}``
    """
    with httpx.stream(
        "POST",
        f"{UI_URL}/agent-stream",
        json={
            "question": question,
            "thread_id": thread_id,
            "include_steps": include_steps,
        },
        timeout=TIMEOUT,
        headers={"Accept": "text/event-stream"},
    ) as response:
        response.raise_for_status()
        buffer = ""
        for raw in response.iter_text():
            buffer += raw
            # SSE có thể chia nhỏ — ghép buffer cho đến khi gặp \n\n
            while "\n\n" in buffer:
                block, buffer = buffer.split("\n\n", 1)
                for line in block.splitlines():
                    if line.startswith("data: "):
                        try:
                            yield json.loads(line[6:])
                        except json.JSONDecodeError:
                            pass


def get_documents() -> dict:
    """Fetch ingested document list and collection summary."""
    r = httpx.get(f"{UI_URL}/documents", timeout=30)
    r.raise_for_status()
    return r.json()


def upload_document(file_name: str, file_bytes: bytes) -> dict:
    """Upload a single file (base64) to ingest into the knowledge base."""
    encoded = base64.b64encode(file_bytes).decode("ascii")
    r = httpx.post(
        f"{UI_URL}/documents/upload",
        json={"file_name": file_name, "content_base64": encoded},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    return r.json()
