"""Thin client for the opencode v2 HTTP API (pinned to opencode v2.3.0; the API is experimental)."""

import json
from collections.abc import AsyncIterator

import httpx


class Opencode:
    def __init__(self, base_url: str, password: str, http: httpx.AsyncClient | None = None):
        self.base_url = base_url.rstrip("/")
        self.http = http or httpx.AsyncClient(
            base_url=self.base_url,
            auth=("opencode", password),
            timeout=httpx.Timeout(30, read=None),
        )

    async def create_session(self, directory: str, model: str | None) -> str:
        body: dict = {"location": {"directory": directory}}
        if model:
            provider, _, model_id = model.partition("/")
            body["model"] = {"providerID": provider, "id": model_id}
        resp = await self.http.post("/api/session", json=body)
        resp.raise_for_status()
        return resp.json()["data"]["id"]

    async def session(self, session_id: str) -> dict | None:
        resp = await self.http.get(f"/api/session/{session_id}")
        return resp.json()["data"] if resp.status_code == 200 else None

    async def register_mcp(self, directory: str, name: str, url: str, headers: dict[str, str]) -> None:
        """Add (or replace) an MCP server for one folder. Lives in memory: re-register after restarts."""
        resp = await self.http.put(
            f"/api/experimental/mcp/{name}",
            params={"location[directory]": directory},
            json={"config": {
                "type": "remote", "url": url, "headers": headers, "oauth": False,
                "codemode": False,  # show our tools as themselves, not wrapped in an `execute` runner
                "timeout": {"execution": 300_000},  # screenshots and deploys take a while
            }},
        )
        resp.raise_for_status()

    async def set_instructions(self, session_id: str, key: str, text: str) -> None:
        resp = await self.http.put(f"/api/experimental/session/{session_id}/instructions/entries/{key}", json={"value": text})
        resp.raise_for_status()

    async def session_exists(self, session_id: str) -> bool:
        resp = await self.http.get(f"/api/session/{session_id}")
        return resp.status_code == 200

    async def prompt(self, session_id: str, text: str) -> None:
        resp = await self.http.post(f"/api/session/{session_id}/prompt", json={"text": text})
        resp.raise_for_status()

    async def interrupt(self, session_id: str) -> None:
        resp = await self.http.post(f"/api/session/{session_id}/interrupt")
        resp.raise_for_status()

    async def messages(self, session_id: str) -> list[dict]:
        """All messages, oldest first (the API pages newest first)."""
        out: list[dict] = []
        cursor = None
        while True:
            params = {"cursor": cursor} if cursor else {}
            resp = await self.http.get(f"/api/session/{session_id}/message", params=params)
            resp.raise_for_status()
            page = resp.json()
            out.extend(page.get("data", []))
            cursor = (page.get("cursor") or {}).get("next")
            if not cursor or not page.get("data"):
                break
        out.reverse()
        return out

    async def permission_requests(self, session_id: str) -> list[dict]:
        resp = await self.http.get(f"/api/session/{session_id}/permission")
        resp.raise_for_status()
        return resp.json().get("data", [])

    async def forms(self, session_id: str) -> list[dict]:
        """Questions the agent is waiting on (opencode's question tool)."""
        resp = await self.http.get(f"/api/session/{session_id}/form")
        resp.raise_for_status()
        return resp.json().get("data", [])

    async def reply_form(self, session_id: str, form_id: str, answer: dict) -> None:
        resp = await self.http.post(f"/api/session/{session_id}/form/{form_id}/reply", json={"answer": answer})
        resp.raise_for_status()

    async def reply_permission(self, session_id: str, request_id: str, decision: str) -> None:
        resp = await self.http.post(
            f"/api/session/{session_id}/permission/{request_id}/reply",
            json={"decision": decision},
        )
        resp.raise_for_status()

    async def events(self) -> AsyncIterator[dict]:
        """Every server event, as parsed JSON payloads."""
        async with self.http.stream("GET", "/api/event") as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if line.startswith("data:"):
                    try:
                        yield json.loads(line[5:].strip())
                    except ValueError:
                        continue
