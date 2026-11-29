"""Google sign-in with a signed session cookie.

Ported from opencode_mobile's Node gateway: Google OAuth (authorization code),
an email allowlist, and an HMAC-signed cookie. The OAuth state lives in a
short-lived signed cookie instead of server memory, so a reload of the API
mid-login does not break it.
"""

import secrets
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from itsdangerous import BadSignature, URLSafeTimedSerializer

from settings import Settings

SESSION_COOKIE = "le_session"
STATE_COOKIE = "le_oauth_state"
STATE_MAX_AGE = 600

GOOGLE_AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO = "https://openidconnect.googleapis.com/v1/userinfo"


def build_router(settings: Settings, http: httpx.AsyncClient | None = None) -> APIRouter:
    router = APIRouter()
    signer = URLSafeTimedSerializer(settings.session_secret)
    session_max_age = settings.session_hours * 3600

    def base(request: Request) -> str:
        # Next forwards /auth/* here and passes the browser's host along as x-forwarded-host.
        return settings.base_for(request.headers.get("x-forwarded-host") or request.headers.get("host"))

    def set_cookie(request: Request, resp: RedirectResponse, name: str, value: str, max_age: int) -> None:
        resp.set_cookie(
            name,
            value,
            max_age=max_age,
            httponly=True,
            secure=base(request).startswith("https://"),
            samesite="lax",
            path="/",
        )

    def fail(request: Request, code: str) -> RedirectResponse:
        resp = RedirectResponse(f"{base(request)}/login?error={code}", status_code=302)
        resp.delete_cookie(STATE_COOKIE, path="/")
        return resp

    @router.get("/auth/google")
    def google_start(request: Request) -> RedirectResponse:
        if not (settings.google_client_id and settings.google_client_secret):
            return fail(request, "config")
        state = secrets.token_urlsafe(24)
        query = urlencode(
            {
                "client_id": settings.google_client_id,
                "redirect_uri": f"{base(request)}/auth/google/callback",
                "response_type": "code",
                "scope": "openid email profile",
                "state": state,
                "prompt": "select_account",
            }
        )
        resp = RedirectResponse(f"{GOOGLE_AUTH}?{query}", status_code=302)
        set_cookie(request, resp, STATE_COOKIE, signer.dumps(state, salt="oauth-state"), STATE_MAX_AGE)
        return resp

    @router.get("/auth/google/callback")
    async def google_callback(request: Request) -> RedirectResponse:
        code = request.query_params.get("code")
        state = request.query_params.get("state")
        cookie = request.cookies.get(STATE_COOKIE)
        if not code or not state or not cookie:
            return fail(request, "expired")
        try:
            expected = signer.loads(cookie, salt="oauth-state", max_age=STATE_MAX_AGE)
        except BadSignature:
            return fail(request, "expired")
        if not secrets.compare_digest(expected, state):
            return fail(request, "expired")

        client = http or httpx.AsyncClient(timeout=10)
        try:
            tok = await client.post(
                GOOGLE_TOKEN,
                data={
                    "code": code,
                    "client_id": settings.google_client_id,
                    "client_secret": settings.google_client_secret,
                    "redirect_uri": f"{base(request)}/auth/google/callback",
                    "grant_type": "authorization_code",
                },
            )
            tok.raise_for_status()
            info = await client.get(
                GOOGLE_USERINFO,
                headers={"authorization": f"Bearer {tok.json()['access_token']}"},
            )
            info.raise_for_status()
            profile = info.json()
        except (httpx.HTTPError, KeyError, ValueError) as err:
            print(f"login failed: {err!r}")
            return fail(request, "failed")
        finally:
            if http is None:
                await client.aclose()

        email = str(profile.get("email", "")).lower()
        if not profile.get("email_verified") or email not in settings.allowed_emails:
            return fail(request, "denied")

        session = {"email": email, "name": profile.get("name"), "picture": profile.get("picture")}
        resp = RedirectResponse(f"{base(request)}/", status_code=302)
        set_cookie(request, resp, SESSION_COOKIE, signer.dumps(session, salt="session"), session_max_age)
        resp.delete_cookie(STATE_COOKIE, path="/")
        return resp

    @router.get("/auth/logout")
    def logout(request: Request) -> RedirectResponse:
        resp = RedirectResponse(f"{base(request)}/login", status_code=302)
        resp.delete_cookie(SESSION_COOKIE, path="/")
        return resp

    @router.get("/api/me")
    def me(user: dict = Depends(current_user_dependency(settings))) -> dict:
        return user

    return router


def current_user_dependency(settings: Settings):
    """FastAPI dependency: the signed-in user's session, or 401."""
    signer = URLSafeTimedSerializer(settings.session_secret)
    max_age = settings.session_hours * 3600

    def current_user(request: Request) -> dict:
        cookie = request.cookies.get(SESSION_COOKIE)
        if not cookie:
            raise HTTPException(status_code=401, detail="not signed in")
        try:
            return signer.loads(cookie, salt="session", max_age=max_age)
        except BadSignature:
            raise HTTPException(status_code=401, detail="not signed in")

    return current_user
