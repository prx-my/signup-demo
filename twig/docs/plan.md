# Plan

**Hackathon:** Toggle Wars (WeMakeDevs × Flagsmith) — Track 02 (AI Agents and Feature Flags) and Track 01 (Test Something Real).
**Submission needs:** public GitHub repo · README with setup and how Flagsmith is used · short demo video.
We build toward the ideal flow in [`README.md`](../README.md) and [`opencode.md`](../opencode.md); deadlines don't cut scope.

## Shape of the app

```text
your workspace (one per email)
  └─ projects (one per repo)
       └─ chats (one per change you ask for)
```

Connections (GitHub, Vercel, later Flagsmith) belong to your workspace.

## The flow

```text
  1  sign in (Google)
  2  Connect GitHub (one popup) → pick a repo → it becomes a project
  3  ask for a change in plain words → a new chat
  4  the agent edits on the chat's own branch, shows before/after screenshots
  5  "change something" → it edits again → new screenshots
  6  GATE 1  "looks good, publish it" → branch pushed → live preview link
  7  the agent sets up the experiment in Flagsmith: the change behind a flag, a metric, 50/50
  8  visitors (simulated) → Flagsmith works out the chance to win → plain numbers in the chat
  9  GATE 2  "ship it" → the winner goes to 100% · the losing code is removed
```

The agent works alone on reading the repo, writing code, wiring the flag and reading results.
It stops for a person at **Gate 1** (before anything goes live) and **Gate 2** (before anything reaches 100%). That split is the Track 02 story.

## What's real

| # | Step | Status |
|---|---|---|
| 1 | Sign in | ✅ Google + allowlist |
| 2 | Connect GitHub, pick a repo | ✅ OAuth App, repo picker, one project per repo, private repos cloned as you |
| 3 | Ask → new chat | ✅ chats with slug URLs from opencode's titles, nested under their project |
| 4–5 | Edit, screenshots, tweaks | ✅ `show_preview`: before/after, phone and desktop |
| 6 | Gate 1 → live link | ✅ `publish`: commit as you, push `le/<id>`, live link (for repos already on Vercel) |
| 7 | Test in Flagsmith | ✅ `setup_experiment` + `start_experiment`: flag, metric, 50/50, in the project's own environment |
| 8 | Visitors, results | ✅ `simulate_visitors`; results card (chance to win, lift with range, rates, table) kept fresh by the server watcher |
| 9 | Gate 2 | ✅ `ship_winner` ends the test with the winner; the agent then removes the losing version and publishes |

## Next, in order

1. **Connect Vercel.** A one-popup Vercel Integration in your workspace's Connections. Adding a repo then creates its Vercel project in *your* Vercel account, and the live link is read from Vercel itself.
2. **Results dashboard** pinned in each project: greyed out until a test has data, then the answer in one sentence, three numbers, conversion over time with its range, the traffic split, what's next, and Export to PDF.
3. **Submission.** README setup + Flagsmith usage, demo video.
