"""SQLite persistence (docs/decisions.md: SQLite until a VPS exists).

The conversation itself lives in opencode's session, so it is not copied here.
We keep: the projects, which opencode session is each user's chat in a project,
and a small per-project key/value state (after recruit's `project_state`).
"""

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
create table if not exists projects (
  slug text primary key,
  title text not null,
  repo_url text not null,
  directory text not null,
  created_by text not null,
  created_at text not null default (datetime('now')),
  full_name text,
  private integer not null default 0
);
create table if not exists github_accounts (
  user_email text primary key,
  github_id integer not null,
  login text not null,
  access_token text not null,
  access_expires_at text,
  refresh_token text,
  refresh_expires_at text,
  scope text,
  connected_at text not null default (datetime('now'))
);
create table if not exists chats (
  id text primary key,
  project text not null references projects(slug) on delete cascade,
  user_email text not null,
  session_id text not null,
  title text,
  branch text not null,
  directory text not null,
  status text not null default 'open',
  live_url text,
  pushed_branch text,
  previews integer not null default 0,
  created_at text not null default (datetime('now')),
  updated_at text not null default (datetime('now'))
);
create index if not exists chats_by_project on chats (project, user_email, updated_at);
create table if not exists flagsmith_envs (
  project text primary key references projects(slug) on delete cascade,
  environment_id integer not null,
  environment_key text not null
);
create table if not exists experiments (
  chat_id text primary key references chats(id) on delete cascade,
  flag text not null,
  feature_id integer not null,
  variant_key text not null,
  variation_id integer not null,
  event text not null,
  metric_id integer not null,
  experiment_id integer,
  status text not null default 'ready',
  results text,
  updated_at text not null default (datetime('now'))
);
create table if not exists project_sessions (
  user_email text not null,
  slug text not null references projects(slug) on delete cascade,
  session_id text not null,
  created_at text not null default (datetime('now')),
  primary key (user_email, slug)
);
create table if not exists project_state (
  user_email text not null,
  slug text not null references projects(slug) on delete cascade,
  key text not null,
  data text not null,
  updated_at text not null default (datetime('now')),
  primary key (user_email, slug, key)
);
-- a chat account (a WhatsApp number, later a Telegram id, ...) linked to one user
create table if not exists chat_links (
  channel text not null,
  handle text not null,
  user_email text not null,
  linked_at text not null default (datetime('now')),
  primary key (channel, handle),
  unique (channel, user_email)
);
-- short codes shown on /connect and sent to the bot to link; single use
create table if not exists link_codes (
  code text primary key,
  user_email text not null,
  expires_at text not null
);
"""


class DB:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with self.connect() as conn:
            conn.executescript(SCHEMA)
            # databases made before GitHub projects existed
            cols = {r["name"] for r in conn.execute("pragma table_info(projects)")}
            if "full_name" not in cols:
                conn.execute("alter table projects add column full_name text")
            if "private" not in cols:
                conn.execute("alter table projects add column private integer not null default 0")

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("pragma foreign_keys = on")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    # projects
    def projects(self, user: str | None = None) -> list[dict]:
        """All projects, or the ones this user can see: the seeded ones plus their own."""
        with self.connect() as conn:
            if user is None:
                return [dict(r) for r in conn.execute("select * from projects order by created_at")]
            return [dict(r) for r in conn.execute(
                "select * from projects where created_by in ('seed', ?) order by created_at", (user,)
            )]

    def project(self, slug: str) -> dict | None:
        with self.connect() as conn:
            row = conn.execute("select * from projects where slug = ?", (slug,)).fetchone()
        return dict(row) if row else None

    def add_project(self, slug: str, title: str, repo_url: str, directory: str, created_by: str,
                    full_name: str | None = None, private: bool = False) -> None:
        with self.connect() as conn:
            conn.execute(
                "insert or ignore into projects (slug, title, repo_url, directory, created_by, full_name, private) "
                "values (?, ?, ?, ?, ?, ?, ?)",
                (slug, title, repo_url, directory, created_by, full_name, int(private)),
            )

    def move_project(self, slug: str, directory: str) -> None:
        with self.connect() as conn:
            conn.execute("update projects set directory = ? where slug = ?", (directory, slug))

    def project_for_repo(self, user: str, full_name: str) -> dict | None:
        with self.connect() as conn:
            row = conn.execute(
                "select * from projects where created_by = ? and lower(full_name) = lower(?)", (user, full_name)
            ).fetchone()
        return dict(row) if row else None

    # GitHub connection (tokens arrive here already encrypted)
    def github_account(self, user: str) -> dict | None:
        with self.connect() as conn:
            row = conn.execute("select * from github_accounts where user_email = ?", (user,)).fetchone()
        return dict(row) if row else None

    def save_github_account(self, user: str, **fields) -> None:
        cols = ["user_email", *fields]
        with self.connect() as conn:
            conn.execute(
                f"insert into github_accounts ({', '.join(cols)}) values ({', '.join('?' for _ in cols)}) "
                f"on conflict (user_email) do update set {', '.join(f'{c} = excluded.{c}' for c in fields)}",
                (user, *fields.values()),
            )

    def delete_github_account(self, user: str) -> None:
        with self.connect() as conn:
            conn.execute("delete from github_accounts where user_email = ?", (user,))

    # chats: one opencode session, folder and branch each
    def add_chat(self, **fields) -> None:
        cols = list(fields)
        with self.connect() as conn:
            conn.execute(f"insert into chats ({', '.join(cols)}) values ({', '.join('?' for _ in cols)})", tuple(fields.values()))

    def chat(self, chat_id: str) -> dict | None:
        with self.connect() as conn:
            row = conn.execute("select * from chats where id = ?", (chat_id,)).fetchone()
        return dict(row) if row else None

    def chats(self, project: str, user: str) -> list[dict]:
        with self.connect() as conn:
            return [dict(r) for r in conn.execute(
                "select * from chats where project = ? and user_email = ? order by updated_at desc", (project, user)
            )]

    def update_chat(self, chat_id: str, **fields) -> None:
        sets = "".join(f"{c} = ?, " for c in fields)  # no fields = just bump updated_at
        with self.connect() as conn:
            conn.execute(f"update chats set {sets}updated_at = datetime('now') where id = ?", (*fields.values(), chat_id))

    def next_preview(self, chat_id: str) -> int:
        with self.connect() as conn:
            conn.execute("update chats set previews = previews + 1 where id = ?", (chat_id,))
            return conn.execute("select previews from chats where id = ?", (chat_id,)).fetchone()["previews"]

    # Flagsmith: an environment per app project, an experiment per chat
    def flagsmith_env(self, project: str) -> dict | None:
        with self.connect() as conn:
            row = conn.execute("select * from flagsmith_envs where project = ?", (project,)).fetchone()
        return dict(row) if row else None

    def set_flagsmith_env(self, project: str, environment_id: int, environment_key: str) -> None:
        with self.connect() as conn:
            conn.execute("insert or replace into flagsmith_envs (project, environment_id, environment_key) values (?, ?, ?)",
                         (project, environment_id, environment_key))

    def experiment(self, chat_id: str) -> dict | None:
        with self.connect() as conn:
            row = conn.execute("select * from experiments where chat_id = ?", (chat_id,)).fetchone()
        if not row:
            return None
        out = dict(row)
        out["results"] = json.loads(out["results"]) if out["results"] else None
        return out

    def save_experiment(self, chat_id: str, **fields) -> None:
        if "results" in fields and fields["results"] is not None:
            fields["results"] = json.dumps(fields["results"])
        cols = list(fields)
        with self.connect() as conn:
            exists = conn.execute("select 1 from experiments where chat_id = ?", (chat_id,)).fetchone()
            if exists:
                conn.execute(f"update experiments set {''.join(f'{c} = ?, ' for c in cols)}updated_at = datetime('now') where chat_id = ?",
                             (*fields.values(), chat_id))
            else:
                conn.execute(f"insert into experiments (chat_id, {', '.join(cols)}) values (?, {', '.join('?' for _ in cols)})",
                             (chat_id, *fields.values()))

    # one opencode session per (user, project) — the first chat design, kept for old data
    def session_of(self, user: str, slug: str) -> str | None:
        with self.connect() as conn:
            row = conn.execute(
                "select session_id from project_sessions where user_email = ? and slug = ?", (user, slug)
            ).fetchone()
        return row["session_id"] if row else None

    def set_session(self, user: str, slug: str, session_id: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "insert into project_sessions (user_email, slug, session_id) values (?, ?, ?) "
                "on conflict (user_email, slug) do update set session_id = excluded.session_id, created_at = datetime('now')",
                (user, slug, session_id),
            )

    # per-project state
    def get_state(self, user: str, slug: str, key: str):
        with self.connect() as conn:
            row = conn.execute(
                "select data from project_state where user_email = ? and slug = ? and key = ?", (user, slug, key)
            ).fetchone()
        return json.loads(row["data"]) if row else None

    def put_state(self, user: str, slug: str, key: str, data) -> None:
        with self.connect() as conn:
            conn.execute(
                "insert into project_state (user_email, slug, key, data) values (?, ?, ?, ?) "
                "on conflict (user_email, slug, key) do update set data = excluded.data, updated_at = datetime('now')",
                (user, slug, key, json.dumps(data)),
            )

    # chat links: which user a WhatsApp number (or other chat account) belongs to
    def add_link_code(self, user: str, code: str, minutes: int) -> None:
        with self.connect() as conn:
            conn.execute("delete from link_codes where user_email = ? or expires_at <= datetime('now')", (user,))
            conn.execute(
                "insert into link_codes (code, user_email, expires_at) values (?, ?, datetime('now', ?))",
                (code, user, f"+{minutes} minutes"),
            )

    def claim_link_code(self, code: str, channel: str, handle: str) -> str | None:
        """Use up a live code and link this chat account to its user; the user's email, or None."""
        with self.connect() as conn:
            row = conn.execute(
                "delete from link_codes where code = ? and expires_at > datetime('now') returning user_email", (code,)
            ).fetchone()
            if not row:
                return None
            # one account per user per channel, one user per account: replace both sides
            conn.execute(
                "delete from chat_links where channel = ? and (handle = ? or user_email = ?)",
                (channel, handle, row["user_email"]),
            )
            conn.execute(
                "insert into chat_links (channel, handle, user_email) values (?, ?, ?)", (channel, handle, row["user_email"])
            )
            return row["user_email"]

    def chat_user(self, channel: str, handle: str) -> str | None:
        with self.connect() as conn:
            row = conn.execute("select user_email from chat_links where channel = ? and handle = ?", (channel, handle)).fetchone()
        return row["user_email"] if row else None

    def chat_link(self, channel: str, user: str) -> dict | None:
        with self.connect() as conn:
            row = conn.execute("select * from chat_links where channel = ? and user_email = ?", (channel, user)).fetchone()
        return dict(row) if row else None

    def delete_chat_link(self, channel: str, user: str) -> None:
        with self.connect() as conn:
            conn.execute("delete from chat_links where channel = ? and user_email = ?", (channel, user))
