"""The MCP endpoint opencode calls for our tools."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

import mcp_server

seen = []


async def echo(chat_id, args):
    seen.append(chat_id)
    return {"chat": chat_id, "said": args.get("text")}


app = FastAPI()
app.include_router(mcp_server.build_router("k", [mcp_server.Tool("echo", "Echo.", {"type": "object"}, echo)]))
client = TestClient(app)
HEADERS = {"x-le-key": "k", "x-le-chat": "abc12345"}


def rpc(method, params=None, headers=HEADERS, rid=1):
    return client.post("/mcp", json={"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}}, headers=headers)


def test_wrong_key_is_refused():
    assert rpc("tools/list", headers={"x-le-key": "nope"}).status_code == 401


def test_initialize_and_list():
    assert rpc("initialize", {"protocolVersion": "2025-06-18"}).json()["result"]["serverInfo"]["name"] == "laughing-engine"
    assert [t["name"] for t in rpc("tools/list").json()["result"]["tools"]] == ["echo"]


def test_call_knows_its_chat():
    out = rpc("tools/call", {"name": "echo", "arguments": {"text": "hi"}}).json()["result"]
    assert out["isError"] is False
    assert '"chat": "abc12345"' in out["content"][0]["text"]


def test_notifications_get_no_body():
    r = client.post("/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"}, headers=HEADERS)
    assert r.status_code == 202
