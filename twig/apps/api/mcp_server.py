"""Our tools for the agent, served as a tiny MCP server (streamable HTTP, JSON responses).

opencode registers this server once per chat folder, with headers naming the chat and
carrying a shared secret, so every tool call knows which chat it belongs to. The agent
decides when to call a tool; the app only renders what comes back.
"""

import hmac
import json
from collections.abc import Awaitable, Callable

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

PROTOCOL = "2025-06-18"

ToolFn = Callable[[str, dict], Awaitable[dict]]


class Tool:
    def __init__(self, name: str, description: str, schema: dict, fn: ToolFn):
        self.name, self.description, self.schema, self.fn = name, description, schema, fn


def build_router(secret: str, tools: list[Tool]) -> APIRouter:
    router = APIRouter()
    by_name = {t.name: t for t in tools}

    def reply(rid, result=None, error=None) -> JSONResponse:
        body = {"jsonrpc": "2.0", "id": rid}
        body["error" if error else "result"] = error or result
        return JSONResponse(body)

    @router.post("/mcp")
    async def mcp(request: Request) -> Response:
        if not hmac.compare_digest(request.headers.get("x-le-key", ""), secret):
            return JSONResponse({"error": "unauthorized"}, status_code=401)
        chat_id = request.headers.get("x-le-chat", "")
        msg = await request.json()
        if isinstance(msg, list):  # batches aren't used by opencode; answer the first request
            msg = next((m for m in msg if "id" in m), msg[0] if msg else {})
        method, rid, params = msg.get("method"), msg.get("id"), msg.get("params") or {}

        if rid is None:  # a notification (e.g. notifications/initialized): nothing to say
            return Response(status_code=202)
        if method == "initialize":
            return reply(rid, {
                "protocolVersion": params.get("protocolVersion", PROTOCOL),
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "laughing-engine", "version": "0.1.0"},
            })
        if method == "ping":
            return reply(rid, {})
        if method == "tools/list":
            return reply(rid, {"tools": [
                {"name": t.name, "description": t.description, "inputSchema": t.schema} for t in tools
            ]})
        if method == "tools/call":
            tool = by_name.get(params.get("name", ""))
            if not tool:
                return reply(rid, error={"code": -32602, "message": f"unknown tool {params.get('name')}"})
            try:
                out = await tool.fn(chat_id, params.get("arguments") or {})
                return reply(rid, {"content": [{"type": "text", "text": json.dumps(out)}], "isError": bool(out.get("error"))})
            except Exception as err:  # the agent should see what went wrong and can try again
                return reply(rid, {"content": [{"type": "text", "text": json.dumps({"error": str(err)[:500]})}], "isError": True})
        return reply(rid, error={"code": -32601, "message": f"method not found: {method}"})

    return router
