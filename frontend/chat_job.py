"""Run one streamed chat request without blocking Streamlit's controls."""

from queue import Empty, Queue
from threading import Event, Thread

from frontend.api_client import stream_chat


class ChatJob:
    def __init__(self, question: str, payload: dict, replace_index: int | None = None):
        self.question = question
        self.replace_index = replace_index
        self.cancelled = Event()
        self.finished = Event()
        self.events: Queue[dict] = Queue()
        Thread(target=self._run, args=(payload,), daemon=True).start()

    def _run(self, payload: dict) -> None:
        stream = stream_chat(payload)
        try:
            for event in stream:
                if self.cancelled.is_set():
                    break
                self.events.put(event)
        except Exception as exc:
            if not self.cancelled.is_set():
                self.events.put({"event": "error", "message": str(exc)})
        finally:
            stream.close()
            self.finished.set()

    def poll(self) -> list[dict]:
        events = []
        while True:
            try:
                events.append(self.events.get_nowait())
            except Empty:
                return events

    def cancel(self) -> None:
        self.cancelled.set()
