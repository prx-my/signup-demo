"""Connect GitHub (OAuth App) and turn a user's repo into a project.

- One popup: /auth/github → GitHub consent → /auth/github/callback.
- The user's tokens are stored encrypted (Fernet, TOKEN_ENCRYPTION_KEY) and refreshed
  before they expire (the app issues 8-hour tokens with a refresh token).
- Disconnect deletes the tokens here and revokes the app's grant on GitHub.
- Git uses the token through an Authorization header passed in the environment,
  so it is never written into a repo's .git/config or onto a command line.
"""

import base64
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from itsdangerous import BadSignature, URLSafeTimedSerializer
from pydantic import BaseModel, Field

from db import DB
from settings import Settings

AUTHORIZE = "https://github.com/login/oauth/authorize"
TOKEN = "https://github.com/login/oauth/access_token"
API = "https://api.github.com"
SCOPES = "repo read:user"  # repo: clone and push to private repos too (accepted trade-off, docs/decisions.md)
STATE_COOKIE = "le_github_state"
STATE_MAX_AGE = 600
REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
SAFE_NEXT = re.compile(r"^/[A-Za-z0-9/_?=&.-]*$")


class NotConnected(Exception):
    """The user has no usable GitHub connection (never connected, or it expired)."""


class NewProject(BaseModel):
    repo: str = Field(pattern=REPO.pattern, max_length=200)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _in(seconds) -> str | None:
    return (_now() + timedelta(seconds=int(seconds))).isoformat() if seconds else None


def _expired(stamp: str | None, margin: int = 120) -> bool:
    return bool(stamp) and datetime.fromisoformat(stamp) <= _now() + timedelta(seconds=margin)


class GitHub:
    def __init__(self, settings: Settings, db: DB, http: httpx.AsyncClient | None = None):
        self.settings = settings
        self.db = db
        self.http = http or httpx.AsyncClient(timeout=15)
        self.fernet = Fernet(settings.token_encryption_key.encode()) if settings.token_encryption_key else None

    @property
    def configured(self) -> bool:
        return bool(self.settings.github_client_id and self.settings.github_client_secret and self.fernet)

    def _seal(self, value: str | None) -> str | None:
        return self.fernet.encrypt(value.encode()).decode() if value else None

    def _open(self, value: str | None) -> str | None:
        if not value:
            return None
        try:
            return self.fernet.decrypt(value.encode()).decode()
        except InvalidToken:
            return None  # the encryption key changed: treat as disconnected

    async def _token_request(self, **data) -> dict:
        resp = await self.http.post(
            TOKEN,
            headers={"accept": "application/json"},
            data={"client_id": self.settings.github_client_id, "client_secret": self.settings.github_client_secret, **data},
        )
        resp.raise_for_status()
        body = resp.json()
        if "access_token" not in body:
            raise httpx.HTTPError(body.get("error_description") or body.get("error") or "no access token")
        return body

    def _store(self, user: str, tok: dict, github_id: int, login: str) -> None:
        self.db.save_github_account(
            user,
            github_id=github_id,
            login=login,
            access_token=self._seal(tok["access_token"]),
            access_expires_at=_in(tok.get("expires_in")),
            refresh_token=self._seal(tok.get("refresh_token")),
            refresh_expires_at=_in(tok.get("refresh_token_expires_in")),
            scope=tok.get("scope"),
        )

    async def token(self, user: str) -> str:
        """A working access token for this user, refreshed if it is about to expire."""
        acct = self.db.github_account(user)
        if not acct or not self.fernet:
            raise NotConnected
        access = self._open(acct["access_token"])
        if access and not _expired(acct["access_expires_at"]):
            return access
        refresh = self._open(acct["refresh_token"])
        if not refresh or _expired(acct["refresh_expires_at"], margin=0):
            raise NotConnected
        try:
            tok = await self._token_request(grant_type="refresh_token", refresh_token=refresh)
        except httpx.HTTPError:
            raise NotConnected
        self._store(user, tok, acct["github_id"], acct["login"])
        return tok["access_token"]

    async def api(self, user: str, method: str, path: str, **kw) -> httpx.Response:
        resp = await self.http.request(
            method,
            API + path,
            headers={"authorization": f"Bearer {await self.token(user)}", "accept": "application/vnd.github+json",
                     "x-github-api-version": "2022-11-28"},
            **kw,
        )
        if resp.status_code == 401:
            raise NotConnected
        return resp

    async def git_env(self, user: str) -> dict[str, str]:
        """Environment for a git command that should act as this user on github.com."""
        basic = base64.b64encode(f"x-access-token:{await self.token(user)}".encode()).decode()
        return {
            **os.environ,
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "http.https://github.com/.extraheader",
            "GIT_CONFIG_VALUE_0": f"Authorization: Basic {basic}",
        }


def _slugify(name: str) -> str:
    return re.sub(r"-{2,}", "-", re.sub(r"[^a-z0-9-]", "-", name.lower())).strip("-")[:48] or "project"


def build_router(settings: Settings, db: DB, gh: GitHub, current_user) -> APIRouter:
    router = APIRouter()
    signer = URLSafeTimedSerializer(settings.session_secret)

    def base(request: Request) -> str:
        return settings.base_for(request.headers.get("x-forwarded-host") or request.headers.get("host"))

    def back(request: Request, next_path: str, result: str) -> RedirectResponse:
        sep = "&" if "?" in next_path else "?"
        resp = RedirectResponse(f"{base(request)}{next_path}{sep}github={result}", status_code=302)
        resp.delete_cookie(STATE_COOKIE, path="/")
        return resp

    def not_connected() -> HTTPException:
        return HTTPException(409, "GitHub is not connected")

    @router.get("/auth/github")
    def connect(request: Request, next: str = "/connect", user: dict = Depends(current_user)) -> RedirectResponse:
        next_path = next if SAFE_NEXT.match(next) else "/connect"
        if not gh.configured:
            return back(request, next_path, "unconfigured")
        state = secrets.token_urlsafe(24)
        query = urlencode({
            "client_id": settings.github_client_id,
            "redirect_uri": f"{base(request)}/auth/github/callback",
            "scope": SCOPES,
            "state": state,
            "allow_signup": "true",
        })
        resp = RedirectResponse(f"{AUTHORIZE}?{query}", status_code=302)
        resp.set_cookie(
            STATE_COOKIE,
            signer.dumps({"state": state, "user": user["email"], "next": next_path}, salt="github-state"),
            max_age=STATE_MAX_AGE, httponly=True, secure=base(request).startswith("https://"), samesite="lax", path="/",
        )
        return resp

    @router.get("/auth/github/callback")
    async def callback(request: Request, user: dict = Depends(current_user)) -> RedirectResponse:
        try:
            saved = signer.loads(request.cookies.get(STATE_COOKIE, ""), salt="github-state", max_age=STATE_MAX_AGE)
        except BadSignature:
            return back(request, "/connect", "expired")
        next_path = saved["next"]
        state = request.query_params.get("state", "")
        if saved["user"] != user["email"] or not secrets.compare_digest(saved["state"], state):
            return back(request, next_path, "expired")
        if request.query_params.get("error"):
            return back(request, next_path, "denied")
        code = request.query_params.get("code")
        if not code:
            return back(request, next_path, "expired")
        try:
            tok = await gh._token_request(code=code, redirect_uri=f"{base(request)}/auth/github/callback")
            me = await gh.http.get(f"{API}/user", headers={"authorization": f"Bearer {tok['access_token']}",
                                                            "accept": "application/vnd.github+json"})
            me.raise_for_status()
            profile = me.json()
        except (httpx.HTTPError, KeyError, ValueError) as err:
            print(f"github connect failed: {err!r}")
            return back(request, next_path, "failed")
        gh._store(user["email"], tok, profile["id"], profile["login"])
        return back(request, next_path, "connected")

    @router.get("/api/github")
    async def status(user: dict = Depends(current_user)) -> dict:
        acct = db.github_account(user["email"])
        if not acct:
            return {"configured": gh.configured, "connected": False}
        try:
            await gh.token(user["email"])  # refreshes if needed, proves the connection still works
        except NotConnected:
            return {"configured": gh.configured, "connected": False, "expired": True, "login": acct["login"]}
        return {"configured": gh.configured, "connected": True, "login": acct["login"], "since": acct["connected_at"]}

    @router.post("/api/github/disconnect")
    async def disconnect(user: dict = Depends(current_user)) -> dict:
        acct = db.github_account(user["email"])
        if acct:
            token = gh._open(acct["access_token"])
            if token:
                # Revoke the grant on GitHub too, so the app disappears from the user's authorized apps.
                try:
                    await gh.http.request(
                        "DELETE", f"{API}/applications/{settings.github_client_id}/grant",
                        auth=(settings.github_client_id, settings.github_client_secret),
                        headers={"accept": "application/vnd.github+json"}, json={"access_token": token},
                    )
                except httpx.HTTPError as err:
                    print(f"github revoke failed: {err!r}")
            db.delete_github_account(user["email"])
        return {"ok": True}

    @router.get("/api/github/repos")
    async def repos(user: dict = Depends(current_user)) -> list[dict]:
        out: list[dict] = []
        try:
            for page in range(1, 6):  # up to 500 repos, most recently pushed first
                resp = await gh.api(user["email"], "GET", "/user/repos", params={
                    "per_page": 100, "page": page, "sort": "pushed", "affiliation": "owner,collaborator,organization_member",
                })
                resp.raise_for_status()
                batch = resp.json()
                out += [{
                    "full_name": r["full_name"], "name": r["name"], "private": r["private"],
                    "description": r.get("description"), "pushed_at": r.get("pushed_at"),
                    "can_push": bool((r.get("permissions") or {}).get("push")),
                    "project": (db.project_for_repo(user["email"], r["full_name"]) or {}).get("slug"),
                } for r in batch]
                if len(batch) < 100:
                    break
        except NotConnected:
            raise not_connected()
        return out

    @router.post("/api/projects", status_code=201)
    async def create_project(body: NewProject, user: dict = Depends(current_user)) -> dict:
        existing = db.project_for_repo(user["email"], body.repo)
        if existing:
            return {"slug": existing["slug"]}
        try:
            resp = await gh.api(user["email"], "GET", f"/repos/{body.repo}")
        except NotConnected:
            raise not_connected()
        if resp.status_code == 404:
            raise HTTPException(404, "That repo doesn't exist, or your GitHub account can't see it")
        resp.raise_for_status()
        repo = resp.json()
        if not (repo.get("permissions") or {}).get("push"):
            raise HTTPException(403, "You need push access to this repo so the agent can open branches")
        taken = {p["slug"] for p in db.projects()}
        slug = _slugify(repo["name"])
        if slug in taken:
            slug = _slugify(f"{repo['owner']['login']}-{repo['name']}")
        n = 2
        while slug in taken:
            slug, n = f"{_slugify(repo['name'])}-{n}", n + 1
        db.add_project(
            slug, repo["name"], repo["clone_url"], str(settings.workspaces_dir / slug), user["email"],
            full_name=repo["full_name"], private=repo["private"],
        )
        return {"slug": slug}

    return router
