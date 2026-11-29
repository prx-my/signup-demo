# Decisions

**Workspace per email.** Each signed-in email has its own workspace: its projects (one repo = one project) and each project's chats. No organisations, teams or shared projects. Anyone signed in can *view* a chat by its link; only its owner writes in it.

**Connections belong to the workspace.** GitHub and Vercel are connected once per workspace, one popup each; tokens are stored encrypted on our side and can be disconnected in one click.

**Stack: Next.js + FastAPI + opencode.** `apps/web` is UI only. `apps/api` (FastAPI) does sign-in, projects, chats and our agent tools. `apps/opencode` starts `opencode serve`. The browser only talks to Next, which forwards `/auth/*` and `/api/*` to FastAPI, so cookies stay on one origin.

**Sign-in: Google + allowlist** (`ALLOWED_EMAILS`), signed session cookies.

**GitHub: OAuth App.** One popup; the agent clones and pushes as you, so every commit is yours. Chosen for its simple setup, accepting that the `repo` scope reaches all of your repos.

**Vercel: Integration popup.** Vercel has no plain OAuth login, so "Connect Vercel" is a Vercel Integration. With it we create each repo's Vercel project in your account and read preview addresses from Vercel's API.

**Flagsmith: the team's account, one environment per app project.** The free plan allows one Flagsmith project, so each app project gets its own environment inside it (its own key, flag values and experiments), created for you; flags carry the project's name because they're shared across environments. Beginners need no Flagsmith account. Writes go through the Admin API with the team key (the MCP server can't start experiments); `complete/` ends a test with the winner. Details: [flagsmith.md](flagsmith.md).

**Agent: opencode does the work; we wrap it.** Pinned to opencode v2.3.0 (its HTTP API is marked experimental). The app's opencode uses its own config folder, not the host's personal one.

**Tests are the agent's tools too.** `setup_experiment`, `start_experiment`, `simulate_visitors`, `show_results`, `ship_winner` — the agent decides when; each draws a card. A preview of a test forces the new version with `?variant=<key>`.

**The server watches; the browser is told.** Flagsmith can't push results and allows one recalculation per 5 minutes, so the server's watcher recalculates at the first allowed moment and pushes changes (results, live links) down the chat's event stream. No polling in the browser.

**The agent's questions are buttons.** When the agent asks with choices (opencode's question tool), the chat shows one button per option and a text box when a custom answer is allowed.

**Agent-driven, not hardcoded.** No stage machine, message classifying or canned prompts. opencode drives one natural conversation; we give it tools (`show_preview`, `publish` and the test tools) through our own MCP endpoint, registered per chat folder, plus short instructions. The UI draws cards from the tool calls; Approve just sends a message. This is also what keeps it repo-agnostic.

**A folder and branch per chat, outside this repo.** Each chat is a git worktree on `le/<chat id>` under `%LOCALAPPDATA%\laughing-engine\workspaces` (`WORKSPACES_DIR`), so the agent can't wander into the app's own code or `.env`, and pnpm doesn't mistake a clone for part of this workspace. Branch names stay short because hosts build preview addresses from them (Vercel's whole label must fit 63 characters).

**Screenshots before links.** Before/after screenshots (phone and desktop) from the project's dev server, taken with the installed Edge via Playwright. They're fast and work for any repo; the live link follows after approval.

**Conversation lives in opencode.** We read history back from the session; SQLite stores projects, chats (session, folder, branch, status, live link) and connections.

**Simulated traffic.** Allowed by the rules. The `simulate_visitors` tool sends identities through Flagsmith's SDK with the public client key, at rates the agent picks (default 10% vs 13%) so the confidence climbs believably. `tools/simulate.py` does the same from the command line.

**Model.** `OPENCODE_MODEL` in `.env`; DeepSeek Flash (Go plan) for everyday use, the strongest model we have for the recorded demo.

**Storage: SQLite.** Hosting: one laptop shared through a Cloudflare tunnel.

**Design: from recruit.** White ground, ink text, hairlines; Geist, Geist Mono labels, Newsreader serif headings; folding project rail; `rise` animation; reduced motion respected. Plain words for a non-technical audience; technical steps fold away.

**No time pressure.** Plans follow the ideal flow; deadlines never cut scope.
