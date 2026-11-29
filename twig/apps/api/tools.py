"""The agent's tools (served over MCP) and the instructions it gets.

The agent decides when to call these; the chat draws a card from what each returns.
- show_preview: before/after screenshots of a page, desktop and phone.
- publish: commit as the chat's owner, push the chat's branch, find its live preview link.
"""

import asyncio
import re
from pathlib import Path

import httpx

import mcp_server
import workspace as ws
from db import DB
from github import GitHub, NotConnected
from settings import Settings

INSTRUCTIONS = """\
You work for someone who is not technical, through the Laughing Engine app. They describe
changes to their website in plain words; you make them, and you can test them on visitors
with Flagsmith.

How to talk:
- Short, plain sentences. No code, file names or jargon (branch, commit, merge, deploy, flag,
  variant) unless they ask. Say "your site", "the new version", "the current version", "a test".
- If the ask is unclear, ask one short question at a time.

Making a change:
- You are in your own copy of their project on a private branch. Nothing you do reaches their
  real site until they approve, so make the change directly.
- After making a change, call show_preview with the page path that shows it (for example "/")
  and a one-line summary. Then ask, in one short sentence, whether it looks right. Don't paste
  screenshot links or addresses; the app shows them.
- If they want something different, change it and call show_preview again.
- Only when they clearly approve, call publish with a short description of the change. The app
  shows the live link; say in one friendly sentence that it's live on its own link and their
  real site hasn't changed. If the link isn't ready yet, say it will appear shortly.
- Never commit, push or create branches yourself; publish does that. Don't read or edit
  anything outside this folder.
- If show_preview fails, say so in one sentence and try it once more; don't investigate the
  app's own servers, ports or files. If it fails again, tell them the preview isn't available
  right now and carry on with what they asked.

Testing a change (an A/B test):
- When they want to test something ("test", "try", "see which works better", "A/B"), keep the
  current version and add the new one beside it: first call setup_experiment (a short flag
  name, a key for the new version, and the event that means success; ask what counts as
  success if it isn't obvious). Wire the code exactly as it says, then call show_preview with
  its query so the screenshot shows the new version.
- After they approve the preview, publish, then call start_experiment and tell them half of
  their visitors will now see the new version.
- This demo has no real traffic: when they want to see it working, call simulate_visitors,
  then show_results. Whenever they ask how it's going, call show_results and sum it up in one
  plain sentence (who's ahead, how sure). Don't list every number; the app shows them.
- Only quote what show_results says. If it's still collecting, say Flagsmith updates the
  numbers every few minutes and when the next update is; don't work out a winner yourself,
  and don't call show_results again in the same reply.
- Only when they say to ship it or pick a winner, call ship_winner. Then remove the losing
  version from the code (keep the winner, drop the flag check), call show_preview, and publish.
"""

SHOT_NAME = re.compile(r"^\d+-(before|after)-(desktop|mobile)\.png$")


def _slugify(text: str) -> str:
    return re.sub(r"-{2,}", "-", re.sub(r"[^a-z0-9-]", "-", text.lower())).strip("-")[:50] or "change"


def chat_slug(chat: dict) -> str:
    return f"{_slugify(chat.get('title') or 'new change')}-{chat['id']}"


def repo_full_name(project: dict) -> str | None:
    if project.get("full_name"):
        return project["full_name"]
    m = re.search(r"github\.com[/:]([^/]+/[^/]+?)(?:\.git)?$", project["repo_url"])
    return m.group(1) if m else None


class Tools:
    def __init__(self, settings: Settings, db: DB, gh: GitHub, dev: ws.DevServers):
        self.settings, self.db, self.gh, self.dev = settings, db, gh, dev
        self.shots_dir = settings.data_dir / "shots"

    def _chat(self, chat_id: str) -> tuple[dict, dict]:
        chat = self.db.chat(chat_id)
        if not chat:
            raise ValueError("this tool only works inside a Laughing Engine chat")
        return chat, self.db.project(chat["project"])

    def shot_file(self, chat_id: str, name: str) -> Path | None:
        if not SHOT_NAME.match(name):
            return None
        path = self.shots_dir / chat_id / name
        return path if path.exists() else None

    # ------------------------------------------------------------ show_preview

    async def show_preview(self, chat_id: str, args: dict) -> dict:
        chat, project = self._chat(chat_id)
        path = "/" + str(args.get("path") or "/").lstrip("/")
        query = str(args.get("query") or "")
        if query and not query.startswith("?"):
            query = "?" + query
        command = args.get("dev_command") or None
        base = Path(project["directory"])
        if not (base / ".git").exists():  # e.g. after WORKSPACES_DIR moved: clone "before" again
            try:
                env = await self.gh.git_env(chat["user_email"])
            except NotConnected:
                env = None
            base.parent.mkdir(parents=True, exist_ok=True)
            await ws.run(["git", "clone", "--quiet", project["repo_url"], str(base)], env=env)
        before_url, after_url = await asyncio.gather(
            self.dev.url(Path(project["directory"]), command),
            self.dev.url(Path(chat["directory"]), command),
        )
        n = self.db.next_preview(chat_id)
        folder = self.shots_dir / chat_id
        jobs, shots = [], {"before": {}, "after": {}}
        for side, base in (("before", before_url), ("after", after_url)):
            for size in ws.SIZES:
                name = f"{n}-{side}-{size}.png"
                # the query (e.g. ?variant=short) only applies to the new version's shot
                jobs.append(ws.screenshot(base + path + (query if side == "after" else ""), folder / name, size))
                shots[side][size] = f"/api/chats/{chat_id}/shots/{name}"
        await asyncio.gather(*jobs)
        self.db.update_chat(chat_id, status="previewing")
        return {"kind": "preview", "n": n, "path": path, "summary": args.get("summary") or "", "shots": shots}

    # ------------------------------------------------------------ publish

    async def _verified(self, url: str) -> bool:
        try:
            async with httpx.AsyncClient(timeout=15, follow_redirects=True) as http:
                return (await http.get(url)).status_code < 400
        except httpx.HTTPError:
            return False

    async def _deployment_url(self, owner: str, full_name: str, branch: str) -> tuple[str | None, str]:
        """The repo's own preview of this branch, from whatever its host reports to GitHub.

        1. GitHub deployments (hosts that use them put the site URL in environment_url).
        2. Commit statuses: Netlify-style hosts link the preview itself; Vercel links its dashboard,
           so we build Vercel's branch address from it and check that it loads.
        """
        resp = await self.gh.api(owner, "GET", f"/repos/{full_name}/deployments", params={"ref": branch, "per_page": 5})
        for dep in resp.json() if resp.status_code == 200 else []:
            statuses = await self.gh.api(owner, "GET", f"/repos/{full_name}/deployments/{dep['id']}/statuses", params={"per_page": 5})
            for st in statuses.json() if statuses.status_code == 200 else []:
                if st.get("state") == "success" and (st.get("environment_url") or st.get("target_url")):
                    return st.get("environment_url") or st.get("target_url"), "ready"

        combined = await self.gh.api(owner, "GET", f"/repos/{full_name}/commits/{branch}/status")
        statuses = (combined.json() or {}).get("statuses", []) if combined.status_code == 200 else []
        if not statuses:
            return None, "waiting"
        state = "building"
        for st in statuses:
            target = st.get("target_url") or ""
            if st.get("state") in ("failure", "error"):
                state = "failed"
            if st.get("state") != "success" or not target:
                continue
            m = re.match(r"https://vercel\.com/([^/]+)/([^/]+)/", target)
            if m:
                team, project = m.groups()
                url = f"https://{project}-git-{_slugify(branch)}-{team}.vercel.app"
                if await self._verified(url):
                    return url, "ready"
                state = "building"  # the alias can lag the status by a few seconds
            elif "github.com" not in target and await self._verified(target):
                return target, "ready"
        return None, state

    async def live(self, chat_id: str, wait: float = 0) -> dict:
        chat, project = self._chat(chat_id)
        full = repo_full_name(project)
        branch = chat.get("pushed_branch")
        out = {"kind": "live", "branch": branch, "live_url": chat.get("live_url"), "state": "ready" if chat.get("live_url") else "none"}
        if not branch or not full:
            return out
        out["github_url"] = f"https://github.com/{full}/tree/{branch}"
        if chat.get("live_url"):
            return out
        loop = asyncio.get_running_loop()
        deadline = loop.time() + wait
        while True:
            url, state = await self._deployment_url(chat["user_email"], full, branch)
            out["state"] = state
            if url:
                self.db.update_chat(chat_id, live_url=url)
                out["live_url"] = url
                return out
            if state == "failed" or loop.time() >= deadline:
                return out
            await asyncio.sleep(5)

    async def publish(self, chat_id: str, args: dict) -> dict:
        chat, project = self._chat(chat_id)
        owner = chat["user_email"]
        try:
            env = await self.gh.git_env(owner)
        except NotConnected:
            return {"error": "The owner of this chat needs to connect GitHub in the app before it can go live."}
        acct = self.db.github_account(owner)
        folder = Path(chat["directory"])
        message = (args.get("message") or chat.get("title") or "Change from Laughing Engine").strip()[:200]

        if await ws.git(folder, "status", "--porcelain"):
            await ws.git(folder, "add", "-A")
            await ws.git(
                folder, "-c", f"user.name={acct['login']}",
                "-c", f"user.email={acct['github_id']}+{acct['login']}@users.noreply.github.com",
                "commit", "--quiet", "-m", message,
            )
        default = await ws.default_branch(Path(project["directory"]))
        ahead = await ws.git(folder, "rev-list", "--count", f"origin/{default}..HEAD")
        if ahead == "0":
            return {"error": "There are no changes to publish yet."}

        # Keep the short le/<id> branch: hosts build preview addresses from branch names, and
        # Vercel cuts long ones unpredictably (the whole label must fit in 63 characters).
        branch = chat["branch"]
        await ws.git(folder, "push", "--quiet", "--force-with-lease", "-u", "origin", branch, env=env)
        self.db.update_chat(chat_id, branch=branch, pushed_branch=branch, status="published", live_url=None)
        return await self.live(chat_id, wait=150)

    # ------------------------------------------------------------ MCP

    def mcp_tools(self) -> list[mcp_server.Tool]:
        return [
            mcp_server.Tool(
                "show_preview",
                "Take before/after screenshots (desktop and phone) of one page of the site, so the person can see the "
                "change. Call after every change. The app shows the screenshots; you just ask if it looks right.",
                {"type": "object", "properties": {
                    "path": {"type": "string", "description": "The page that shows the change, e.g. \"/\" or \"/pricing\"."},
                    "summary": {"type": "string", "description": "One plain sentence on what changed."},
                    "query": {"type": "string", "description": "Only for tests: added to the new version's address so it shows, e.g. \"?variant=short\"."},
                    "dev_command": {"type": "string", "description": "Only if the site isn't started with its usual dev script: the command to run it, with {port} where the port goes."},
                }, "required": ["path", "summary"]},
                self.show_preview,
            ),
            mcp_server.Tool(
                "publish",
                "Put the approved change live on its own preview branch and get the link. Only call after the person "
                "clearly approves. Returns the live preview link when the site's host has built it.",
                {"type": "object", "properties": {
                    "message": {"type": "string", "description": "A short description of the change."},
                }, "required": ["message"]},
                self.publish,
            ),
        ]
