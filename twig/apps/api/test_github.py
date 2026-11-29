"""Connect GitHub, refresh, repos, projects and disconnect — with GitHub faked (run: uv run pytest)."""

import asyncio
import base64
import json
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi import FastAPI
from fastapi.testclient import TestClient
from itsdangerous import URLSafeTimedSerializer

import auth
import github
from db import DB
from settings import Settings

ME = "me@example.com"


class FakeGitHub:
    """Just enough of github.com and api.github.com."""

    def __init__(self):
        self.issued = 0
        self.revoked = []
        self.repos = [
            {"full_name": "me/app", "name": "app", "private": True, "clone_url": "https://github.com/me/app.git",
             "owner": {"login": "me"}, "permissions": {"push": True}},
            {"full_name": "other/lib", "name": "lib", "private": False, "clone_url": "https://github.com/other/lib.git",
             "owner": {"login": "other"}, "permissions": {"push": False}},
        ]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == github.TOKEN:
            form = parse_qs(request.content.decode())
            if form.get("grant_type") == ["refresh_token"] and form["refresh_token"] != ["refresh-1"]:
                return httpx.Response(200, json={"error": "bad_refresh_token"})
            self.issued += 1
            return httpx.Response(200, json={
                "access_token": f"access-{self.issued}", "expires_in": 28800,
                "refresh_token": f"refresh-{self.issued}", "refresh_token_expires_in": 15897600, "scope": "repo,read:user",
            })
        auth_header = request.headers.get("authorization", "")
        if request.url.path.startswith("/applications/") and request.method == "DELETE":
            self.revoked.append(json.loads(request.content)["access_token"])
            return httpx.Response(204)
        if not auth_header.startswith("Bearer access-"):
            return httpx.Response(401)
        if request.url.path == "/user":
            return httpx.Response(200, json={"id": 42, "login": "me"})
        if request.url.path == "/user/repos":
            return httpx.Response(200, json=self.repos)
        if request.url.path.startswith("/repos/"):
            name = request.url.path.removeprefix("/repos/")
            repo = next((r for r in self.repos if r["full_name"] == name), None)
            return httpx.Response(200, json=repo) if repo else httpx.Response(404)
        return httpx.Response(404)


@pytest.fixture
def env(tmp_path):
    settings = Settings(
        public_urls=("http://localhost:3000",), google_client_id="g", google_client_secret="g",
        session_secret="test-secret", allowed_emails=frozenset({ME}), session_hours=1,
        github_client_id="gh-client", github_client_secret="gh-secret",
        token_encryption_key=Fernet.generate_key().decode(), workspaces_dir=tmp_path / "ws",
    )
    db = DB(tmp_path / "app.db")
    fake = FakeGitHub()
    gh = github.GitHub(settings, db, http=httpx.AsyncClient(transport=httpx.MockTransport(fake)))
    app = FastAPI()
    app.include_router(github.build_router(settings, db, gh, auth.current_user_dependency(settings)))
    client = TestClient(app, follow_redirects=False)
    client.gh = gh
    client.cookies.set(auth.SESSION_COOKIE, URLSafeTimedSerializer("test-secret").dumps({"email": ME}, salt="session"))
    return client, db, fake


def connect(client):
    start = client.get("/auth/github", params={"next": "/new"})
    query = parse_qs(urlparse(start.headers["location"]).query)
    assert query["redirect_uri"] == ["http://localhost:3000/auth/github/callback"]
    assert query["scope"] == ["repo read:user"]
    return client.get("/auth/github/callback", params={"code": "c", "state": query["state"][0]})


def test_connect_stores_encrypted_tokens(env):
    client, db, _ = env
    done = connect(client)
    assert done.headers["location"] == "http://localhost:3000/new?github=connected"
    acct = db.github_account(ME)
    assert acct["login"] == "me"
    assert "access-1" not in acct["access_token"]  # encrypted at rest
    assert client.get("/api/github").json() == {"configured": True, "connected": True, "login": "me", "since": acct["connected_at"]}


def test_wrong_state_is_rejected(env):
    client, db, _ = env
    client.get("/auth/github")
    done = client.get("/auth/github/callback", params={"code": "c", "state": "forged"})
    assert done.headers["location"].endswith("github=expired")
    assert db.github_account(ME) is None


def test_expired_token_is_refreshed(env):
    client, db, fake = env
    connect(client)
    with db.connect() as conn:  # make the access token look expired
        conn.execute("update github_accounts set access_expires_at = '2000-01-01T00:00:00+00:00'")
    assert client.get("/api/github").json()["connected"] is True
    assert fake.issued == 2  # one connect, one refresh


def test_repos_and_creating_a_project(env):
    client, db, _ = env
    connect(client)
    repos = client.get("/api/github/repos").json()
    assert [(r["full_name"], r["can_push"]) for r in repos] == [("me/app", True), ("other/lib", False)]
    made = client.post("/api/projects", json={"repo": "me/app"})
    assert made.status_code == 201 and made.json() == {"slug": "app"}
    p = db.project("app")
    assert p["created_by"] == ME and p["private"] == 1 and p["full_name"] == "me/app"
    assert client.post("/api/projects", json={"repo": "me/app"}).json() == {"slug": "app"}  # same repo, same project
    assert client.get("/api/github/repos").json()[0]["project"] == "app"


def test_repo_without_push_access_is_refused(env):
    client, _, _ = env
    connect(client)
    assert client.post("/api/projects", json={"repo": "other/lib"}).status_code == 403
    assert client.post("/api/projects", json={"repo": "nobody/nothing"}).status_code == 404


def test_repos_need_a_connection(env):
    client, _, _ = env
    assert client.get("/api/github/repos").status_code == 409


def test_disconnect_revokes_and_forgets(env):
    client, db, fake = env
    connect(client)
    client.post("/api/github/disconnect")
    assert fake.revoked == ["access-1"]
    assert db.github_account(ME) is None
    assert client.get("/api/github").json()["connected"] is False


def test_git_gets_the_token_as_a_header_not_in_the_url(env):
    client, _, _ = env
    connect(client)
    git_env = asyncio.run(client.gh.git_env(ME))
    assert git_env["GIT_CONFIG_KEY_0"] == "http.https://github.com/.extraheader"
    assert git_env["GIT_CONFIG_VALUE_0"] == "Authorization: Basic " + base64.b64encode(b"x-access-token:access-1").decode()
    assert git_env["GIT_TERMINAL_PROMPT"] == "0"
