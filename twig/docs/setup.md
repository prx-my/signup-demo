# Setup

## Use the shared app (no install)

Open **https://opencode.medhanshk.me** and sign in with Google. It works while the host laptop is on and running it.

To get in, your Google email must be in **both** places:
1. `ALLOWED_EMAILS` in the host's `.env` (our app's list), then restart the API.
2. Google Cloud → Google Auth Platform → Audience → **Test users**, while the consent screen is in Testing mode (otherwise Google blocks you before you reach the app).

## Host the shared app (one laptop)

Two terminals in the repo root:

```powershell
pnpm dev
```
```powershell
pnpm tunnel
```

`pnpm tunnel` runs Cloudflare's tunnel: an outbound connection only, no ports opened, and it fails closed when stopped. It reads from `.env`:

| Key | Value |
|---|---|
| `PUBLIC_URL` | `http://localhost:3000,https://opencode.medhanshk.me` — sign-in returns to whichever address you came from |
| `TUNNEL_NAME` / `TUNNEL_HOSTNAME` | `opencode` / `opencode.medhanshk.me` (the tunnel and DNS from opencode_mobile, reused) |
| `TUNNEL_CREDENTIALS` | `.local/tunnel-credentials.json` — the tunnel's secret |
| `CLOUDFLARED_BIN` | `.local/cloudflared.exe` |

`.local/` is git-ignored and holds the host's tunnel files (credentials, Cloudflare `cert.pem` for managing tunnels and DNS, `cloudflared.exe`), copied from opencode_mobile so this repo doesn't depend on another folder. Relative paths in `.env` are read from the repo root.

Google already allows `https://opencode.medhanshk.me/auth/google/callback`. Everyone shares the host's opencode and its model key (Go plan caps); each person's projects and chats are their own — see [architecture.md](architecture.md).

## Run it on your laptop (developers)

**Once:**
1. Install Node 24, pnpm 10, [uv](https://docs.astral.sh/uv/), git.
2. Install opencode v2.3.0 and log in to its model provider (the Go plan by default).
3. Get the team `.env` from a teammate and put it in the repo root. It's git-ignored; never commit it. (`.env.example` lists every key.)
4. `pnpm install`

**Every time:** `pnpm dev` from the repo root. It starts three things:

| App | Port | What |
|---|---|---|
| `apps/web` | 3000 | the site — open http://localhost:3000 |
| `apps/api` | 8000 | FastAPI: sign-in, projects, chat |
| `apps/opencode` | 4097 | `opencode serve`, localhost only, password from `.env` |

Google sign-in needs `http://localhost:3000/auth/google/callback` listed in the OAuth client's redirect URIs (already done for the team client).

**GitHub:** the team OAuth App's keys are in the shared `.env` (`GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`), with `TOKEN_ENCRYPTION_KEY` for stored tokens. Its redirect URIs already include `http://localhost:3000/auth/github/callback` and the shared address.

**Tests:** `cd apps/api && uv run pytest`

## Gotchas

- **Edits inside OneDrive** sometimes don't trigger hot reload. Restart the dev server if a change doesn't show.
- **Live chat progress needs `compress: false`** in `apps/web/next.config.ts` (gzip holds back the event stream).
- **Old styles through the tunnel:** Cloudflare caches files for 4 hours unless told `no-store`; the dev server now sends that for `/_next/*`. If a page still looks unstyled, hard-refresh once (Ctrl+Shift+R).
- **opencode not found:** set `OPENCODE_BIN` in `.env` to the binary's path.
- **Changes to the API don't show:** uvicorn's reload misses edits inside OneDrive; restart the API.
- **Screenshots** use the installed Microsoft Edge (or Chrome) through Playwright; no browser download.
- **Port 4097 busy:** another `opencode serve` is running; stop it or change `OPENCODE_URL`.
