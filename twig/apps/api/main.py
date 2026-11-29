import asyncio
import hashlib
import hmac
import os
import re
from contextlib import asynccontextmanager

from fastapi import FastAPI

import auth
import chat
import github
import mcp_server
import settings
import workspace
from channels import whatsapp
from db import DB
from experiment_tools import ExperimentTools
from flagsmith_client import Flagsmith
from opencode_client import Opencode
from tools import Tools
from watcher import Bus, Watcher

config = settings.load()
db = DB(config.data_dir / "app.db")
oc = Opencode(config.opencode_url, config.opencode_password)
current_user = auth.current_user_dependency(config)
gh = github.GitHub(config, db)
dev = workspace.DevServers(config.data_dir / "devlogs")
tools = Tools(config, db, gh, dev)
fs = Flagsmith(config.flagsmith_api_key, config.flagsmith_project_id) if config.flagsmith_api_key and config.flagsmith_project_id else None
experiments = ExperimentTools(db, fs)
bus = Bus()
watcher = Watcher(db, bus, experiments, tools)

# opencode calls our MCP endpoint from the same machine; the key keeps anyone else out.
MCP_KEY = hmac.new(config.session_secret.encode(), b"laughing-engine-mcp", hashlib.sha256).hexdigest()
MCP_URL = os.environ.get("API_URL", "http://127.0.0.1:8000").rstrip("/") + "/mcp"

if config.seed_repo:
    name = re.sub(r"\.git$", "", config.seed_repo.rstrip("/").split("/")[-1])
    slug = re.sub(r"[^a-z0-9-]", "-", name.lower())
    db.add_project(slug, name, config.seed_repo, str(config.workspaces_dir / slug), "seed")
# Projects follow WORKSPACES_DIR; their clone is made again there on first use. Existing chats keep their folders.
for p in db.projects():
    want = str(config.workspaces_dir / p["slug"])
    if p["directory"] != want:
        db.move_project(p["slug"], want)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    watching = asyncio.create_task(watcher.run())  # refreshes tests and live links, pushes what changed
    yield
    watching.cancel()
    dev.stop_all()  # don't leave the projects' dev servers running


app = FastAPI(title="Laughing Engine API", lifespan=lifespan)
# The browser only talks to Next.js, which forwards /auth/* and /api/* here,
# so everything is same-origin and no CORS is needed. /mcp is only called by opencode.
app.include_router(auth.build_router(config))
app.include_router(github.build_router(config, db, gh, current_user))
app.include_router(chat.build_router(config, db, oc, gh, tools, current_user, config.opencode_model, MCP_URL, MCP_KEY, bus, experiments))
app.include_router(mcp_server.build_router(MCP_KEY, tools.mcp_tools() + experiments.mcp_tools()))
# Meta calls the webhook (it checks its own signature); /api/whatsapp/* uses the session.
CONNECT_URL = next((u for u in config.public_urls if u.startswith("https://")), config.public_urls[0]) + "/connect"
app.include_router(whatsapp.build_router(db, current_user, CONNECT_URL))


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
