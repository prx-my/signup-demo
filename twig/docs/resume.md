# Resume here

Last updated **2026-11-29**. Read this first, then [plan.md](plan.md).

## Where we are

The flow up to a live link works end to end, driven by the agent, in the real UI:

```text
user asks for a change (plain words, from /p/<project>)
  → chat gets its own folder + branch, opencode titles it → URL /p/<project>/<title>-<id>
  → agent edits, then calls show_preview → before/after screenshots (phone + desktop)
  → user asks for a tweak → agent edits → show_preview again
  → user clicks "Looks good, publish it" (just a message)
  → agent calls publish → commit as the user, push le/<id> → live link card
```

Measured on `signup-demo`: first preview in ~32 s, a tweak in ~30 s, live link ~24 s after approval. The live page showed the change; the commit was authored by the user (GitHub noreply email), no co-author.

**Next:** Connect Vercel, then Flagsmith (see [plan.md](plan.md)).

## Rules we agreed (also in memory)

- **One workspace per email**: projects (one repo each), chats inside projects. No organisations or teams.
- **Agent-driven, not hardcoded.** No stage machine, message classifying or canned prompts. opencode decides; we give it tools and draw their results.
- **Repo-agnostic.** Nothing tied to `signup-demo`; the agent works out each repo.
- **No time pressure, no production-safety detours** (it's a hackathon project).
- **Never add Claude as co-author** in any commit or PR.

## How the pieces fit

| Piece | File | Notes |
|---|---|---|
| Chats, projects API | `apps/api/chat.py` | `POST /api/projects/{p}/chats` (fetch → worktree → session → our tools + instructions → prompt), `GET/POST /api/chats/{id}…`. View by link for anyone signed in; write owner-only. Instructions re-sent with every message. |
| Agent tools | `apps/api/tools.py` | `show_preview(path, summary, dev_command?)`, `publish(message)`, and the `INSTRUCTIONS` text. |
| MCP endpoint | `apps/api/mcp_server.py` | `POST /mcp`, key from the session secret, chat from the `x-le-chat` header. Registered per chat folder with `codemode:false`. |
| Folders, dev servers, screenshots | `apps/api/workspace.py`, `shoot.py` | Dev server logs in `apps/api/data/devlogs/`, screenshots in `apps/api/data/shots/<chat>/`. |
| UI | `apps/web/components/chat.tsx`, `cards.tsx`, `rail.tsx`; routes `app/p/[slug]` and `app/p/[slug]/[chat]` | Preview card defaults to the phone view (readable at card size). |

## Things learned the hard way

- opencode must use its **own config** (`XDG_CONFIG_HOME` → `apps/opencode/config/`), or it loads the host's personal MCP servers.
- MCP registration is per folder: `?location[directory]=…`; set `codemode:false` or tools get wrapped in `execute`.
- Clones live inside this pnpm workspace → pnpm needs `--ignore-workspace`.
- **Vercel reports through commit statuses, not GitHub deployments**, and links its dashboard. We build its branch address `<project>-git-<branch>-<team>.vercel.app` and check it loads. That label must fit 63 characters, so branches stay short: `le/<id>`.
- Windows releases a killed dev server's files a moment later; uvicorn `--reload` misses edits in OneDrive — restart the API after changes.

## Running

`pnpm dev` (web, API, opencode) and `pnpm tunnel` for the shared address. Servers started from a Claude session stop when it closes.

## Paused here (2026-11-29, usage limit)

- **Flagsmith flow works end to end** in chat `8d37ea87` ("Signup form A/B test"): setup → preview (forced `?variant=short`) → publish → start → 800 simulated visitors → results card (98%, +67%) → `ship_winner`. See [flagsmith.md](flagsmith.md).
- **Last step unverified:** after `ship_winner`, the agent's cleanup preview failed (first preview after moving workspaces to `%LOCALAPPDATA%` raced a half-finished `pnpm install`). Fixed in `workspace.py` (install check uses the package manager's completion file; 5-minute start) and the agent's rules (don't investigate our servers; retry once). **Restart the API**, then in that chat ask it to show the final version and publish.
- **Not committed:** your `.env.example` edit (Vercel slots) plus my `FLAGSMITH_PROJECT_ID` line — commit it when you're happy with the Vercel part.
- **Next:** Connect Vercel (needs your Integration's client id/secret/slug in `.env`), then the results dashboard, then submission.
