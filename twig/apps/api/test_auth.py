"""Auth flow tests with Google mocked out (run: uv run pytest)."""

from urllib.parse import parse_qs, urlparse

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient

import auth
from settings import Settings

SETTINGS = Settings(
    public_urls=("http://localhost:3000", "https://share.example.com"),
    google_client_id="client-id",
    google_client_secret="client-secret",
    session_secret="test-secret",
    allowed_emails=frozenset({"allowed@example.com"}),
    session_hours=1,
)


def make_client(email: str = "allowed@example.com", verified: bool = True, base_url: str = "http://testserver") -> TestClient:
    def google(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/token":
            return httpx.Response(200, json={"access_token": "tok"})
        return httpx.Response(200, json={"email": email, "email_verified": verified, "name": "A"})

    http = httpx.AsyncClient(transport=httpx.MockTransport(google))
    app = FastAPI()
    app.include_router(auth.build_router(SETTINGS, http=http))
    return TestClient(app, follow_redirects=False, base_url=base_url)


def start_login(client: TestClient) -> str:
    resp = client.get("/auth/google")
    assert resp.status_code == 302
    query = parse_qs(urlparse(resp.headers["location"]).query)
    assert query["redirect_uri"] == ["http://localhost:3000/auth/google/callback"]
    return query["state"][0]


def test_full_login_sets_session_and_me_works():
    client = make_client()
    state = start_login(client)
    resp = client.get("/auth/google/callback", params={"code": "c", "state": state})
    assert resp.status_code == 302
    assert resp.headers["location"] == "http://localhost:3000/"
    me = client.get("/api/me")
    assert me.status_code == 200
    assert me.json()["email"] == "allowed@example.com"


def test_email_not_on_allowlist_is_denied():
    client = make_client(email="stranger@example.com")
    state = start_login(client)
    resp = client.get("/auth/google/callback", params={"code": "c", "state": state})
    assert resp.headers["location"].endswith("/login?error=denied")
    assert client.get("/api/me").status_code == 401


def test_unverified_email_is_denied():
    client = make_client(verified=False)
    state = start_login(client)
    resp = client.get("/auth/google/callback", params={"code": "c", "state": state})
    assert resp.headers["location"].endswith("/login?error=denied")


def test_wrong_state_is_rejected():
    client = make_client()
    start_login(client)
    resp = client.get("/auth/google/callback", params={"code": "c", "state": "forged"})
    assert resp.headers["location"].endswith("/login?error=expired")


def test_tampered_session_cookie_is_rejected():
    client = make_client()
    client.cookies.set(auth.SESSION_COOKIE, "not-a-real-session")
    assert client.get("/api/me").status_code == 401


def test_missing_google_config_reports_it():
    app = FastAPI()
    unset = Settings(**{**SETTINGS.__dict__, "google_client_id": "", "google_client_secret": ""})
    app.include_router(auth.build_router(unset))
    resp = TestClient(app, follow_redirects=False).get("/auth/google")
    assert resp.headers["location"].endswith("/login?error=config")


def test_logout_clears_session():
    client = make_client()
    state = start_login(client)
    client.get("/auth/google/callback", params={"code": "c", "state": state})
    client.get("/auth/logout")
    assert client.get("/api/me").status_code == 401


def test_sign_in_returns_to_the_address_it_started_on():
    client = make_client(base_url="https://testserver")  # secure cookies only travel over https
    resp = client.get("/auth/google", headers={"x-forwarded-host": "share.example.com"})
    query = parse_qs(urlparse(resp.headers["location"]).query)
    assert query["redirect_uri"] == ["https://share.example.com/auth/google/callback"]
    assert "secure" in resp.headers["set-cookie"].lower()
    done = client.get("/auth/google/callback", params={"code": "c", "state": query["state"][0]}, headers={"x-forwarded-host": "share.example.com"})
    assert done.headers["location"] == "https://share.example.com/"


def test_unknown_host_falls_back_to_the_first_address():
    resp = make_client().get("/auth/google", headers={"x-forwarded-host": "evil.example.com"})
    query = parse_qs(urlparse(resp.headers["location"]).query)
    assert query["redirect_uri"] == ["http://localhost:3000/auth/google/callback"]
