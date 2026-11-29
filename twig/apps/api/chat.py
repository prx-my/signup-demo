"""Projects and their chats.

A chat is one change request: its own opencode session, its own folder (a git worktree)
and its own branch. opencode titles the session after the first reply; the title gives the
chat its shareable URL. Anyone signed in can open a chat by its link; only its owner can
write in it. Messages are read back from opencode, and live progress is relayed from
opencode's event stream, filtered to the chat's session.
"""

import asyncio
import json
import re
import secrets
from pathlib import Path

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

import workspace as ws
from db import DB
from github import GitHub, NotConnected
from opencode_client import Opencode
from settings import Settings
from tools import INSTRUCTIONS, Tools, chat_slug

SLUG = re.compile(r"^[a-z0-9-]{1,64}$")
CHAT_ID = re.compile(r"^[0-9a-f]{8}$")
OUR_TOOLS = {
    "show_preview": "preview", "publish": "live",
    "setup_experiment": "experiment", "start_experiment": "experiment",
    "simulate_visitors": "visitors", "show_results": "results", "ship_winner": "shipped",
}


class Prompt(BaseModel):
    text: str = Field(min_length=1, max_length=8000)


class Answer(BaseModel):
    answer: dict[str, str | list[str]]


class PermissionReply(BaseModel):
    decision: str = Field(pattern="^(once|always|reject)$")


def _tool_card(name: str, state: dict) -> dict | None:
    """Our own tools come back as cards (opencode names MCP tools <server>_<tool>)."""
    short = name.split("_", 1)[1] if name.startswith("laughing-engine_") else None
    if short not in OUR_TOOLS:
        return None
    card = {"kind": OUR_TOOLS[short], "status": state.get("status")}
    for part in state.get("content") or []:
        if part.get("type") == "text":
            try:
                card.update(json.loads(part["text"]))
            except ValueError:
                card["error"] = part["text"][:300]
    if state.get("status") == "error" and "error" not in card:
        card["error"] = str(state.get("error") or "the tool failed")[:300]
    return card


def to_message(m: dict) -> dict | None:
    """opencode's message → what the chat shows: who, text, the tools used, and our cards."""
    kind = m.get("type")
    if kind == "user":
        return {"id": m["id"], "who": "you", "text": m.get("text", "")}
    if kind != "assistant":
        return None
    text, tools, cards = [], [], []
    for part in m.get("content", []):
        if part.get("type") == "text" and part.get("text", "").strip():
            text.append(part["text"])
        elif part.get("type") == "tool":
            state = part.get("state") or {}
            card = _tool_card(part.get("name") or "", state)
            if card:
                cards.append(card)
            else:
                tools.append({"name": part.get("name"), "status": state.get("status"), "target": _target(state.get("input") or {})})
    if not text and not tools and not cards:
        return None
    out = {"id": m["id"], "who": "bot", "text": "\n\n".join(text), "tools": tools, "cards": cards}
    if m.get("error"):
        out["error"] = str(m["error"])[:500]
    return out


def _target(inp: dict) -> str | None:
    for key in ("path", "filePath", "command", "pattern", "url"):
        if isinstance(inp.get(key), str):
            return inp[key]
    return None


def build_router(settings: Settings, db: DB, oc: Opencode, gh: GitHub, tools: Tools, current_user, model: str | None,
                 mcp_url: str, mcp_key: str, bus=None, experiments=None) -> APIRouter:
    router = APIRouter(prefix="/api")
    clone_locks: dict[str, asyncio.Lock] = {}

    # ------------------------------------------------------------ helpers

    def project_or_404(slug: str, user: dict) -> dict:
        if not SLUG.match(slug):
            raise HTTPException(400, "bad project")
        p = db.project(slug)
        # seeded projects are everyone's; a connected repo belongs to the person who added it
        if not p or p["created_by"] not in ("seed", user["email"]):
            raise HTTPException(404, "no such project")
        return p

    def chat_or_404(chat_id: str) -> dict:
        chat = db.chat(chat_id) if CHAT_ID.match(chat_id) else None
        if not chat:
            raise HTTPException(404, "no such chat")
        return chat

    def owner_only(chat: dict, user: dict) -> None:
        if chat["user_email"] != user["email"]:
            raise HTTPException(403, "Only the person who started this chat can write in it")

    async def git_env(p: dict, user: dict) -> dict | None:
        try:
            return await gh.git_env(user["email"])
        except NotConnected:
            if p["created_by"] == "seed":
                return None  # public seed repo: reading works without a token
            raise HTTPException(409, "Connect GitHub again to work on this project")

    async def ensure_clone(p: dict, env: dict | None) -> None:
        directory = Path(p["directory"])
        async with clone_locks.setdefault(p["slug"], asyncio.Lock()):
            if not (directory / ".git").exists():
                directory.parent.mkdir(parents=True, exist_ok=True)
                await ws.run(["git", "clone", "--quiet", p["repo_url"], str(directory)], env=env)

    async def wire_agent(chat: dict) -> None:
        """Give the chat's folder our tools. opencode keeps these in memory, so do it before every prompt."""
        await oc.register_mcp(chat["directory"], "laughing-engine", mcp_url, {"x-le-key": mcp_key, "x-le-chat": chat["id"]})

    async def sync_title(chat: dict) -> dict:
        info = await oc.session(chat["session_id"])
        title = (info or {}).get("title")
        if title and not title.lower().startswith("new session") and title != chat.get("title"):
            db.update_chat(chat["id"], title=title)
            chat = {**chat, "title": title}
        return chat

    def chat_card(chat: dict, project: dict, user: dict) -> dict:
        return {
            "id": chat["id"], "slug": chat_slug(chat), "title": chat.get("title") or "New change",
            "project": project["slug"], "project_title": project["title"], "status": chat["status"],
            "live_url": chat.get("live_url"), "branch": chat.get("pushed_branch"),
            "owner": chat["user_email"], "can_write": chat["user_email"] == user["email"],
            "updated_at": chat["updated_at"],
        }

    def upstream(err: Exception) -> HTTPException:
        if isinstance(err, ws.WorkspaceError):
            return HTTPException(502, str(err))
        return HTTPException(502, f"the agent is not reachable ({type(err).__name__}); is opencode running?")

    # ------------------------------------------------------------ projects

    @router.get("/projects")
    def projects(user: dict = Depends(current_user)) -> list[dict]:
        out = []
        for p in db.projects(user["email"]):
            out.append({
                "slug": p["slug"], "title": p["title"], "repo": p["repo_url"], "private": bool(p["private"]),
                "chats": [{"id": c["id"], "slug": chat_slug(c), "title": c.get("title") or "New change",
                           "status": c["status"], "updated_at": c["updated_at"]} for c in db.chats(p["slug"], user["email"])],
            })
        return out

    @router.post("/projects/{slug}/chats", status_code=201)
    async def new_chat(slug: str, body: Prompt, user: dict = Depends(current_user)) -> dict:
        """Start a change: fresh folder and branch from the latest code, a session there, then the first message."""
        p = project_or_404(slug, user)
        env = await git_env(p, user)
        chat_id = secrets.token_hex(4)
        directory = settings.workspaces_dir / "chats" / p["slug"] / chat_id
        try:
            await ensure_clone(p, env)
            async with clone_locks.setdefault(p["slug"], asyncio.Lock()):
                default = await ws.refresh_base(Path(p["directory"]), env)
                await ws.add_worktree(Path(p["directory"]), directory, f"le/{chat_id}", f"origin/{default}")
            session_id = await oc.create_session(str(directory), model)
            chat = {"id": chat_id, "project": p["slug"], "user_email": user["email"], "session_id": session_id,
                    "title": body.text.strip().splitlines()[0][:60], "branch": f"le/{chat_id}", "directory": str(directory)}
            db.add_chat(**chat)
            await wire_agent(chat)
            await oc.set_instructions(session_id, "laughing-engine", INSTRUCTIONS)
            await oc.prompt(session_id, body.text)
        except (httpx.HTTPError, ws.WorkspaceError) as err:
            raise upstream(err)
        return {"id": chat_id, "slug": chat_slug(db.chat(chat_id))}

    # ------------------------------------------------------------ one chat

    @router.get("/chats/{chat_id}")
    async def read_chat(chat_id: str, user: dict = Depends(current_user)) -> dict:
        chat = chat_or_404(chat_id)
        project = db.project(chat["project"])
        try:
            chat = await sync_title(chat)
            raw = await oc.messages(chat["session_id"])
            perms = await oc.permission_requests(chat["session_id"])
            forms = await oc.forms(chat["session_id"])
        except httpx.HTTPError as err:
            raise upstream(err)
        last = next((m for m in reversed(raw) if m.get("type") in ("user", "idle")), None)
        return {
            "chat": chat_card(chat, project, user),
            "messages": [x for x in (to_message(m) for m in raw) if x],
            "permissions": [{"id": r["id"], "action": r.get("action"), "resources": r.get("resources", []), "message": r.get("message")} for r in perms],
            # the agent asking the person something, with choices (opencode's question tool)
            "questions": [{"id": f["id"], "fields": [{
                "key": q["key"], "title": q.get("title"), "description": q.get("description"),
                "options": [{"value": o["value"], "label": o.get("label") or o["value"], "description": o.get("description")} for o in q.get("options") or []],
                "custom": bool(q.get("custom")), "multiple": q.get("type") == "array",
            } for q in f.get("fields", [])]} for f in forms],
            # this chat's test as last saved (the watcher keeps it fresh and says so over the stream)
            "experiment": experiments.experiment_card(chat_id) if experiments else None,
            # working = the last user turn has no idle marker after it
            "busy": bool(last and last.get("type") == "user"),
        }

    @router.post("/chats/{chat_id}/messages", status_code=202)
    async def send(chat_id: str, body: Prompt, user: dict = Depends(current_user)) -> dict:
        chat = chat_or_404(chat_id)
        owner_only(chat, user)
        try:
            await wire_agent(chat)
            await oc.set_instructions(chat["session_id"], "laughing-engine", INSTRUCTIONS)  # keep older chats current
            await oc.prompt(chat["session_id"], body.text)
        except httpx.HTTPError as err:
            raise upstream(err)
        db.update_chat(chat_id)  # bump updated_at so the chat rises in the sidebar
        return {"ok": True}

    @router.post("/chats/{chat_id}/stop")
    async def stop(chat_id: str, user: dict = Depends(current_user)) -> dict:
        chat = chat_or_404(chat_id)
        owner_only(chat, user)
        await oc.interrupt(chat["session_id"])
        return {"ok": True}

    @router.post("/chats/{chat_id}/permission/{request_id}")
    async def permission(chat_id: str, request_id: str, body: PermissionReply, user: dict = Depends(current_user)) -> dict:
        chat = chat_or_404(chat_id)
        owner_only(chat, user)
        await oc.reply_permission(chat["session_id"], request_id, body.decision)
        return {"ok": True}

    @router.post("/chats/{chat_id}/answer/{form_id}")
    async def answer(chat_id: str, form_id: str, body: Answer, user: dict = Depends(current_user)) -> dict:
        chat = chat_or_404(chat_id)
        owner_only(chat, user)
        try:
            await wire_agent(chat)  # the agent may call our tools right after the answer
            await oc.reply_form(chat["session_id"], form_id, body.answer)
        except httpx.HTTPError as err:
            raise upstream(err)
        return {"ok": True}

    @router.get("/chats/{chat_id}/shots/{name}")
    def shot(chat_id: str, name: str, user: dict = Depends(current_user)) -> FileResponse:
        path = tools.shot_file(chat_or_404(chat_id)["id"], name)
        if not path:
            raise HTTPException(404, "no such screenshot")
        return FileResponse(path, media_type="image/png", headers={"cache-control": "private, max-age=31536000, immutable"})

    @router.get("/chats/{chat_id}/live")
    async def live(chat_id: str, user: dict = Depends(current_user)) -> dict:
        chat_or_404(chat_id)
        return await tools.live(chat_id)

    @router.get("/chats/{chat_id}/events")
    async def events(chat_id: str, user: dict = Depends(current_user)) -> StreamingResponse:
        chat = chat_or_404(chat_id)
        sid = chat["session_id"]

        async def stream():
            # one queue, fed by opencode's events (filtered to this session) and by our own (the bus)
            out: asyncio.Queue = asyncio.Queue(maxsize=500)
            ours = bus.subscribe(chat_id) if bus else None

            async def from_opencode():
                async for ev in oc.events():
                    data = ev.get("data") or {}
                    if data.get("sessionID") != sid:
                        continue
                    kind = ev.get("type")
                    if kind in ("session.reasoning.delta", "session.tool.input.delta"):
                        continue
                    if kind == "session.text.delta":
                        await out.put({"type": "delta", "message": data.get("assistantMessageID"), "text": data.get("delta", "")})
                    else:
                        await out.put({"type": kind})

            async def from_bus():
                while True:
                    await out.put(await ours.get())

            pumps = [asyncio.create_task(from_opencode())] + ([asyncio.create_task(from_bus())] if ours else [])
            try:
                yield ": connected\n\n"
                while True:
                    try:
                        payload = await asyncio.wait_for(out.get(), timeout=25)
                        yield f"data: {json.dumps(payload)}\n\n"
                    except asyncio.TimeoutError:
                        if all(p.done() for p in pumps):
                            return
                        yield ": keep-alive\n\n"
            except (httpx.HTTPError, asyncio.CancelledError):
                return
            finally:
                for p in pumps:
                    p.cancel()
                if ours:
                    bus.unsubscribe(chat_id, ours)

        return StreamingResponse(stream(), media_type="text/event-stream", headers={"cache-control": "no-cache", "x-accel-buffering": "no"})

    return router
