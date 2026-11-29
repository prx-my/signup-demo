# OpenCode — how it actually runs

```text
                        ┌──────────────────────────────────┐
                        │ WhatsApp / web chat              │
                        │ "build the login page this way"  │
                        └────────────────┬─────────────────┘
                                         ▼
  ┌──────────────────────────────────────────────────────────────────────────────┐
  │ GATEWAY  ·  cloudflared tunnel  ·  VPS                                       │
  │ auth cookie · workspace lookup · run queue                                   │
  │ writes run row + events to Postgres                                          │
  │ OAuth callback:  /oauth/callback?code&state                                  │
  └──────────────────────────────────────┬───────────────────────────────────────┘
                                         ▼
  ┌──────────────────────────────────────────────────────────────────────────────┐
  │ CONTAINER  ·  workspace: acme  ·  run: 123                                   │
  │ /repo                              clone · branch exp/run-123                │
  │ $HOME/.config/opencode/opencode.json   (mounted read-only)                   │
  │ $HOME/.local/share/opencode/           tokens · sessions · cost db           │
  │ opencode serve  ·  127.0.0.1:4096                                            │
  └──────────────────────────────────────┬───────────────────────────────────────┘
                     ┌───────────────────┴───────────────────┐
                     ▼                                       ▼
      ┌──────────────────────────────┐        ┌──────────────────────────────┐
      │ OPENCODE GO                  │        │ MCP SERVERS                  │
      │ 1 key · deepseek-v4.1-flash  │        │ flagsmith · vercel · github  │
      └──────────────┬───────────────┘        └──────────────┬───────────────┘
                     └───────────────────┴───────────────────┘
                                         ▼
  ┌──────────────────────────────────────────────────────────────────────────────┐
  │ AGENT LOOP  ·  opencode session                                              │
  │ reads repo → edits → runs build → screenshots before/after                   │
  │ retries up to 3 times, then reports failure instead of guessing              │
  └──────────────────────────────────────┬───────────────────────────────────────┘
                                         ▼
  ┌──────────────────────────────────────────────────────────────────────────────┐
  │ git push origin exp/run-123  ·  commit + diff stored in run row              │
  └──────────────────────────────────────┬───────────────────────────────────────┘
                                         ▼
  ┌──────────────────────────────────────────────────────────────────────────────┐
  │ VERCEL  ·  preview build for the branch                                      │
  │ https://acme-git-exp-run-123.vercel.app                                      │
  └──────────────────────────────────────┬───────────────────────────────────────┘
                                         ▼
  ┌──────────────────────────────────────────────────────────────────────────────┐
  │ GATE 1  ·  WhatsApp:  preview + diff + "what will be counted"                │
  │ Priya: "approve"   →   merge to main  ·  flag 50%  ·  rollback armed         │
  └──────────────────────────────────────┬───────────────────────────────────────┘
                                         ▼
  ┌──────────────────────────────────────────────────────────────────────────────┐
  │ RECORD  ·  Postgres run row + event log                                      │
  │ diff · screenshots · tokens · duration · approval · rollback handle          │
  └──────────────────────────────────────┬───────────────────────────────────────┘
                                         ▼
  ┌──────────────────────────────────────────────────────────────────────────────┐
  │ END OF RUN                                                                   │
  │ container destroyed  ·  volume kept: config · tokens · sessions · cost       │
  └──────────────────────────────────────────────────────────────────────────────┘

  OAUTH — one callback, routed by state
    user taps [Connect Vercel]
          │
          ▼
    gateway /oauth/start?provider=vercel&ws=acme
    state = acme + nonce  (10 min)
          │
          ▼
    Vercel consent → gateway /oauth/callback?code&state
          │
          ▼
    route by state → container acme
    POST /api/integration/{id}/connect/oauth/{attempt}/complete
          │
          ▼
    token → ~/.local/share/opencode  (per-workspace volume)
    opencode.json names the server; it never holds the token

  VOLUME — per workspace
    /srv/ws/acme/
      home/.config/opencode/opencode.json   MCP servers + env (read-only mount)
      home/.local/share/opencode/           tokens · sessions · cost db
      repo/                                 clone; the agent writes only here
```

## What Priya experiences

- She texts a WhatsApp number, like texting a person.
- She gets back a preview link and a question: "approve?"
- She replies "approve" or "make it smaller."
- She never installs anything, never sees a terminal, never hears the word "agent."

## What is actually happening

- Her message hits our gateway, which pushes it into her own OpenCode session.
- That session is the same OpenCode a developer uses, just with WhatsApp as the screen.
- Everything below is OpenCode doing the work; we only wrap it.

## Where it lives

- One VPS. No serverless, no Kubernetes, no cloud sprawl.
- One Docker container per workspace run.
- `opencode serve` runs **inside** that container on `127.0.0.1:4096` — it is never exposed to the internet.
- The gateway is the only public process on the box.

## How the tunnel works

- `cloudflared` runs on the VPS and opens an **outbound** connection to Cloudflare.
- No inbound ports, no firewall holes, no certificates to manage.
- Cloudflare maps `opencode.yourdomain.com` → gateway on `127.0.0.1:4173`.
- WhatsApp webhooks and browsers reach the gateway through that tunnel.
- If the tunnel dies, nothing is exposed — it fails closed.

## How a message travels

- WhatsApp → Meta → Cloudflare → tunnel → gateway.
- Gateway checks the session cookie, finds the workspace, picks the run.
- Gateway calls the container's OpenCode API (`POST /api/session/{id}/prompt`).
- OpenCode streams progress back as events; the gateway relays the useful bits to WhatsApp.

## What OpenCode does for free

- Plans the change, reads the repo, edits files, runs the build, retries on failure.
- Remembers the conversation, so "make it smaller" works an hour later.
- Speaks MCP, so Flagsmith, Vercel and GitHub are config lines, not code.
- Handles OAuth and stores the tokens.
- Enforces tool permissions server-side.
- Swaps models with one config line.
- Records the cost of every message — that's our meter.
- Exposes sessions, diffs, branches and events over HTTP.

## Files and secrets

- `/repo` is the clone; it is the only place the agent writes.
- `$HOME/.config/opencode/opencode.json` is mounted **read-only** from the workspace volume — it names the MCP servers, never the tokens.
- `$HOME/.local/share/opencode` holds the tokens, sessions and cost DB.
- Config and tokens live outside the repo, so a bad `git add -A` cannot commit them.

## OAuth, in one breath

- She taps "Connect Vercel," the gateway sends her to Vercel with `state = workspace + nonce`.
- Vercel calls back to one fixed URL; the gateway reads the state and forwards the code to *her* container.
- The token lands in her volume. The JSON stays clean.

## Shipping

- OpenCode commits to `exp/run-123` and pushes with a GitHub token scoped to that repo.
- Vercel sees the branch and builds a preview automatically.
- The gateway stores the URL, diff and screenshots, then asks her in WhatsApp.
- "Approve" merges and flips the flag; "no" rolls back.
- The container is destroyed; the volume stays.

## What we build, what we outsource

- **Ours:** WhatsApp adapter, login, container lifecycle, OAuth routing, preview wiring, approval gate, Postgres record, meter.
- **OpenCode's:** the agent loop, tools, memory, permissions, MCP client, credentials, model handling, cost tracking.

## Honest caveats

- OpenCode's HTTP API is labelled experimental — pin the version.
- The Go key has 5-hour and weekly caps — fine for a demo, not a billing model.
- DeepSeek Flash is fine for text and spacing changes, weaker on risky multi-file edits.
- Swapping to Claude Agent SDK later should only touch one function; if it touches more, the abstraction is wrong.
