"""Server-side watching, pushed to the browser — so nobody polls.

Flagsmith can't push experiment results (no webhook or stream for them) and recalculates at
most once every 5 minutes, so the server asks on everyone's behalf at the first allowed
moment and pushes what changed down the chat's event stream. Same for a published branch's
live link while its host is building it.
"""

import asyncio
from collections import defaultdict

from db import DB


class Bus:
    """In-process events per chat; each open chat stream subscribes."""

    def __init__(self):
        self.subscribers: dict[str, set[asyncio.Queue]] = defaultdict(set)

    def subscribe(self, chat_id: str) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=100)
        self.subscribers[chat_id].add(q)
        return q

    def unsubscribe(self, chat_id: str, q: asyncio.Queue) -> None:
        self.subscribers[chat_id].discard(q)

    def publish(self, chat_id: str, payload: dict) -> None:
        for q in list(self.subscribers.get(chat_id, ())):
            try:
                q.put_nowait(payload)
            except asyncio.QueueFull:
                pass  # a stalled browser tab; it reloads the chat on reconnect anyway


class Watcher:
    TICK = 15  # seconds between looks; Flagsmith's own 5-minute limit paces the real work

    def __init__(self, db: DB, bus: Bus, experiments, tools):
        self.db, self.bus, self.experiments, self.tools = db, bus, experiments, tools

    async def run(self) -> None:
        while True:
            try:
                await self.tick()
            except asyncio.CancelledError:
                raise
            except Exception as err:  # keep watching; one bad chat mustn't stop the rest
                print(f"watcher: {err!r}")
            await asyncio.sleep(self.TICK)

    async def tick(self) -> None:
        with self.db.connect() as conn:
            running = [r["chat_id"] for r in conn.execute("select chat_id from experiments where status = 'running' and experiment_id is not null")]
            waiting = [r["id"] for r in conn.execute(
                "select id from chats where status = 'published' and live_url is null and pushed_branch is not null "
                "and updated_at > datetime('now', '-15 minutes')")]
        for chat_id in running:
            before = (self.db.experiment(chat_id) or {}).get("results") or {}
            card = await self.experiments.latest(chat_id, wait_to_settle=False)
            if card and card.get("updated_now"):
                self.bus.publish(chat_id, {"type": "le.results"})
            elif card and before.get("as_of") != card.get("as_of"):
                self.bus.publish(chat_id, {"type": "le.results"})
        for chat_id in waiting:
            live = await self.tools.live(chat_id)
            if live.get("live_url"):
                self.bus.publish(chat_id, {"type": "le.live"})
