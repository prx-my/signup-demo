# Architecture

## Runtime

```text
Browser (anyone on ALLOWED_EMAILS)
   │  Google sign-in
   ▼
Next.js :3000  ──/auth, /api──►  FastAPI :8000 ──/mcp◄── opencode calls our tools
                                   │  Basic auth, localhost only
                                   ▼
                                 opencode serve :4097   one server, one model key
```

One laptop runs all three and shares them at https://opencode.medhanshk.me through a Cloudflare tunnel. Nobody installs anything to use the app.

## Data

```text
workspace (your email)
  ├─ connections: GitHub (encrypted tokens) · Vercel (next)
  └─ projects (one per repo)
       ├─ Flagsmith environment (inside the team's one Flagsmith project)
       └─ chats: opencode session · folder · branch le/<id> · status · live link · its test
```

SQLite at `apps/api/data/app.db`. Conversations stay in opencode's own store; screenshots in `apps/api/data/shots/`, dev server logs in `apps/api/data/devlogs/`.

## Chats, folders and tools

```text
<WORKSPACES_DIR>/<project>/               the project's clone at its default branch  → "before"
<WORKSPACES_DIR>/chats/<project>/<chat>/  a git worktree on le/<chat>                → "after"
(WORKSPACES_DIR defaults to %LOCALAPPDATA%\laughing-engine\workspaces — outside this repo)

opencode session (location = the chat folder)
   └─ MCP "laughing-engine" registered for that folder, header x-le-chat=<chat>
        ├─ show_preview → both dev servers → screenshots → preview card
        ├─ publish      → commit as you → push le/<chat> → preview link → live card
        └─ setup / start / simulate / results / ship → Flagsmith → test cards
```

- A new chat fetches the latest code, adds a worktree and branch, starts a session there, registers our tools for that folder, sets our instructions and sends your first message.
- The registration lives in opencode's memory, so it's repeated before every message; so are the instructions.
- **Watcher** (`apps/api/watcher.py`): every 15 s it refreshes running tests' numbers (once Flagsmith allows) and published branches' live links, saves them, and pushes `le.results` / `le.live` down each chat's event stream, merged with opencode's events.
- **Questions:** opencode's question tool shows up as forms; the chat answers them with buttons.
- The live link comes from what the repo's host reports to GitHub (deployments, or Vercel's commit status → its branch address, checked before use). With Connect Vercel it comes from Vercel's API.

## GitHub

- **Connect:** `/auth/github` → GitHub consent (`repo read:user`) → `/auth/github/callback`. One OAuth App; its redirect URIs list `<each PUBLIC_URL>/auth/github/callback`.
- **Tokens:** encrypted with `TOKEN_ENCRYPTION_KEY` (Fernet) and refreshed when they expire. Changing the key disconnects everyone.
- **Disconnect:** deletes the tokens and revokes the app's grant on GitHub.
- **Git as you:** the token reaches git as an `Authorization` header through `GIT_CONFIG_*` environment variables — never in a URL, `.git/config` or a command line.

## Teammates

- **Developers** run everything locally ([setup.md](setup.md)): install opencode, log in to its provider, copy the shared `.env`, `pnpm dev`.
- **Everyone else** opens https://opencode.medhanshk.me while the host laptop runs `pnpm dev` and `pnpm tunnel`.
