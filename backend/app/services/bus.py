"""Olay yayını: kamera thread'lerinden WebSocket istemcilerine güvenli aktarım."""
from __future__ import annotations

import asyncio
import json
import logging

log = logging.getLogger(__name__)


class EventBus:
    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._queues: set[asyncio.Queue] = set()

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=200)
        self._queues.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self._queues.discard(q)

    def _put_all(self, msg: str) -> None:
        for q in list(self._queues):
            try:
                q.put_nowait(msg)
            except asyncio.QueueFull:
                pass  # yavaş istemci: mesaj düşer

    def publish(self, kind: str, data: dict) -> None:
        """Her thread'den çağrılabilir."""
        msg = json.dumps({"type": kind, "data": data}, default=str, ensure_ascii=False)
        if self._loop is None or self._loop.is_closed():
            return
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is self._loop:
            self._put_all(msg)
        else:
            self._loop.call_soon_threadsafe(self._put_all, msg)


bus = EventBus()
