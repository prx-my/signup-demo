"""Configuration, read from the repo-root .env (shared by the team) and the environment."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


def _required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} is not set; copy .env.example to .env and fill it in")
    return value


@dataclass(frozen=True)
class Settings:
    # Every address the browser may reach the app on (Next.js), e.g. localhost and the
    # shared tunnel. Sign-in redirects back to whichever one the request came in on.
    public_urls: tuple[str, ...]
    google_client_id: str
    google_client_secret: str
    session_secret: str
    allowed_emails: frozenset[str]
    session_hours: int
    flagsmith_api_key: str = ""
    flagsmith_project_id: int = 0
    github_client_id: str = ""
    github_client_secret: str = ""
    token_encryption_key: str = ""
    opencode_url: str = "http://127.0.0.1:4097"
    opencode_password: str = ""
    opencode_model: str | None = None
    # The project every new install starts with (docs/plan.md: one demo repo for now).
    seed_repo: str | None = None
    data_dir: Path = ROOT / "apps" / "api" / "data"
    # Outside this repo on purpose: the agent works in these folders and must not find the app's
    # own code or .env next to them (and pnpm mustn't mistake them for part of this workspace).
    workspaces_dir: Path = Path(os.environ.get("WORKSPACES_DIR") or Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") / "laughing-engine" / "workspaces")

    def base_for(self, host: str | None) -> str:
        """The public URL matching this request's host; the first one if none match."""
        for url in self.public_urls:
            if host and url.split("://", 1)[1] == host.lower():
                return url
        return self.public_urls[0]


def load() -> Settings:
    emails = os.environ.get("ALLOWED_EMAILS", "")
    return Settings(
        public_urls=tuple(u.strip().rstrip("/") for u in os.environ.get("PUBLIC_URL", "http://localhost:3000").split(",") if u.strip()),
        # Optional so the app still starts; sign-in reports "not configured" until set.
        google_client_id=os.environ.get("GOOGLE_CLIENT_ID", "").strip(),
        google_client_secret=os.environ.get("GOOGLE_CLIENT_SECRET", "").strip(),
        session_secret=_required("SESSION_SECRET"),
        allowed_emails=frozenset(e.strip().lower() for e in emails.split(",") if e.strip()),
        session_hours=int(os.environ.get("SESSION_HOURS", "168")),
        flagsmith_api_key=os.environ.get("FLAGSMITH_API_KEY", "").strip(),
        flagsmith_project_id=int(os.environ.get("FLAGSMITH_PROJECT_ID") or 0),
        github_client_id=os.environ.get("GITHUB_CLIENT_ID", "").strip(),
        github_client_secret=os.environ.get("GITHUB_CLIENT_SECRET", "").strip(),
        token_encryption_key=os.environ.get("TOKEN_ENCRYPTION_KEY", "").strip(),
        opencode_url=os.environ.get("OPENCODE_URL", "http://127.0.0.1:4097"),
        opencode_password=_required("OPENCODE_PASSWORD"),
        opencode_model=os.environ.get("OPENCODE_MODEL") or None,
        seed_repo=os.environ.get("SEED_REPO") or None,
    )
