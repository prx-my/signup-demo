```text
      ┌──────────────────────────────────────────────────────────────┐
      │ SIGN UP                                                      │
      │ workspace (one per email) → projects (one per repo)          │
      │ one login · many projects · every action attributed          │
      └──────────────────────────────┬───────────────────────────────┘
                                     ▼
      ┌──────────────────────────────────────────────────────────────┐
      │ CONNECT  ·  one popup each  ·  no API keys                   │
      │ their site + repo  ·  their Flagsmith  ·  their analytics    │
      │ OAuth handled by the connector platform                      │
      │ tokens held on our side  ·  revoke in one click              │
      └──────────────────────────────┬───────────────────────────────┘
                                     ▼
      ┌──────────────────────────────────────────────────────────────┐
      │ CHANNELS  ·  enabled later, optional                         │
      │ any chat client  →  becomes your main interface              │
      │ channel adapters normalize into one command                  │
      └──────────────────────────────┬───────────────────────────────┘
                                     ▼
      ┌──────────────────────────────────────────────────────────────┐
      │ CONVERSATION  ·  not one shot                                │
      │ "test a shorter signup form"  ·  back-and-forth until clear  │
      └──────────────────────────────┬───────────────────────────────┘
                                     ▼
      ┌──────────────────────────────────────────────────────────────┐
      │ OUR AGENT                                                    │
      │ reads the repo  ·  sandbox  ·  diff builder                  │
      │ understands the ask · asks back when unclear                 │
      │ implements on a branch · opens the preview URL               │
      └──────────────────────────────┬───────────────────────────────┘
                                     ▼
      ┌──────────────────────────────────────────────────────────────┐
      │ GATE 1 — HUMAN APPROVES                                      │
      │ sees: the diff · the preview · what will be counted          │
      └──────────────────────────────┬───────────────────────────────┘
                                     ▼
      ┌──────────────────────────────────────────────────────────────┐
      │ DEPLOY                                                       │
      │ preview → production, behind a flag                          │
      │ 50% of visitors see variant B                                │
      │ rollback armed before anything goes live                     │
      └──────────────────────────────┬───────────────────────────────┘
          ┌─────────────────┬────────┴────────┬─────────────────┐
          ▼                 ▼                 ▼                 ▼
   ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐
   │ SITE         │  │ FLAGS        │  │ ANALYTICS    │  │ EVENT LOG    │
   │ live traffic │  │ exposure     │  │ managed      │  │ every action │
   │ [theirs]     │  │ + metric     │  │ [optional]   │  │ [ours]       │
   └──────┬───────┘  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘
          └─────────────────┴────────┬────────┴─────────────────┘
                                     ▼
      ┌──────────────────────────────────────────────────────────────┐
      │ WORKSPACE  ·  the system of record                           │
      │ live test · plain numbers · verdict                          │
      │ runs · diffs · history · audit                               │
      │ rollback · export                                            │
      └──────────────────────────────┬───────────────────────────────┘
                                     ▼
      ┌──────────────────────────────────────────────────────────────┐
      │ GATE 2 — SHIP THE WINNER?                                    │
      │ yes → 100% of traffic     ·     no → rollback                │
      └──────────────────────────────┬───────────────────────────────┘
                                     ▼
      ┌──────────────────────────────────────────────────────────────┐
      │ METER                                                        │
      │ plan / credits → invoice → renew                             │
      │ expansion: seats · agency · enterprise                       │
      └──────────────────────────────────────────────────────────────┘

 ours: app · agent · tool layer · connector platform · event log · meter
 theirs: the site · their Flagsmith org · their analytics accounts
 rule: two human gates — nothing ships, nothing reaches 100%, without one
```

```text
   AFTER THE BACKBONE EXISTS
   connect a channel → that chat becomes your interface

    ┌──────────────────────────────────────────────┐
    │ CONNECT ANY CHANNEL   ·   optional, later    │
    │                                              │
    │ web chat      WhatsApp      Telegram         │
    │ Discord       Slack         email            │
    │ SMS           API / CLI     your product     │
    │                                              │
    │ …and any new chat client, as it appears      │
    └──────────────────────┬───────────────────────┘
                           ▼
    ┌──────────────────────────────────────────────┐
    │ CHANNEL ADAPTERS                             │
    │ one command · one identity · one workspace   │
    └──────────────────────┬───────────────────────┘
                           ▼
    ┌──────────────────────────────────────────────┐
    │ ONE BACKBONE                                 │
    │ agent · gates · workspace · record · meter   │
    └──────────────────────────────────────────────┘

    same flow · same record · same gates in every one.
    connect Telegram → Telegram is your main chat.
    connect nothing → the web app is.
```

```text
    ┌────────────────────────────────────────────────────────────────┐
    │ DAY 0  ·  10:02  ·  WHATSAPP                                   │
    │ Priya: "the signup form has too many fields —                  │
    │         test a shorter one"                                    │
    └───────────────────────────────┬────────────────────────────────┘
                                    ▼
    ┌────────────────────────────────────────────────────────────────┐
    │ THE BACKBONE                                                   │
    │ reads the repo · understands the ask                           │
    │ implements variant B on a branch · preview URL                 │
    │ records the run                                                │
    └───────────────────────────────┬────────────────────────────────┘
                                    ▼
    ┌────────────────────────────────────────────────────────────────┐
    │ BACK ON WHATSAPP                                               │
    │ "preview ready — here is the diff and the preview link"        │
    │ counts: completed signups · one metric, nothing else           │
    │ Priya: "approve"                                               │
    └───────────────────────────────┬────────────────────────────────┘
                                    ▼
    ┌────────────────────────────────────────────────────────────────┐
    │ THE BACKBONE                                                   │
    │ deploys to 50% of visitors · rollback armed                    │
    │ event log starts · the chat can close now                      │
    └───────────────────────────────┬────────────────────────────────┘
                                    ▼
    ┌────────────────────────────────────────────────────────────────┐
    │ DAY 3  ·  09:00  ·  WHATSAPP                                   │
    │ Priya: "how is it going?"                                      │
    │ "B is ahead, 78% confident — about two more days"              │
    └───────────────────────────────┬────────────────────────────────┘
                                    ▼
    ┌────────────────────────────────────────────────────────────────┐
    │ DAY 5  ·  18:00  ·  WHATSAPP                                   │
    │ "B wins: 91% confidence, +18% signups, ~$400/mo"               │
    │ Priya: "ship it"                                               │
    └───────────────────────────────┬────────────────────────────────┘
                                    ▼
    ┌────────────────────────────────────────────────────────────────┐
    │ THE BACKBONE                                                   │
    │ rolls out to 100% · deletes the losing code                    │
    │ closes the record · updates the invoice                        │
    └───────────────────────────────┬────────────────────────────────┘
                                    ▼
    ┌────────────────────────────────────────────────────────────────┐
    │ ANY TIME  ·  WHATSAPP                                          │
    │ "send me the report"  →  report.pdf                            │
    │ the same run is in the web app: diff · preview · history       │
    └────────────────────────────────────────────────────────────────┘

  one channel, one backbone, one record —
  the web app is the same run in a bigger window.
```

## Docs

What we are building now, decisions, setup and status: [`docs/`](docs/README.md). This file and [`opencode.md`](opencode.md) are the long-term vision.
