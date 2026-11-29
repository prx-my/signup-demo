# Connectors — plan

> Agreed 2026-11-29. This is the plan for the connector layer, not a description of
> what is built. Update the **Status** column as pieces land.

## Who owns what

| Area | Owner |
|---|---|
| Chat channels: WhatsApp, Telegram, Slack, Discord | Prakhar |
| Site connectors: Shopify, WordPress | Prakhar |
| Google sign-in, GitHub OAuth, OpenCode on the VPS (per-user workspaces) | Medhansh |
| Product web app at `twig.vertexfold.com` | Medhansh |

## Where it runs

Everything lives on one VPS behind a cloudflared tunnel.

```
internet ──▶ cloudflared ──▶ twig.vertexfold.com ──▶ Next :3000 ──/api/*──▶ apps/api :8000
                                                     (sign-in, profile)     /api/webhooks/* = Meta, Telegram, Slack
OpenCode  ──  private, never exposed; runs on the owner's OpenCode token, one workspace per user
```

Next already forwards `/api/*` to FastAPI and its sign-in gate skips `/api/`, so webhooks
need no extra routing. Each webhook checks its own signature instead of a session.

**Temporary setup (2026-11-29):** while the full app isn't on the VPS yet, a separate
Cloudflare tunnel `twigs` sends only `twig.vertexfold.com/api/webhooks/*` straight to a
local FastAPI. Retire it (tunnel + DNS record) when the app's own tunnel takes the hostname.

## Scope today

| Piece | Today | Status |
|---|---|---|
| WhatsApp (Meta Cloud API, verified number) | yes | webhook + sending built (`apps/api/channels/whatsapp.py`), live end to end on twig.vertexfold.com (2026-11-29); linking by code built |
| Shopify | yes | planned |
| WordPress | yes | planned |
| Telegram | backup channel if time allows | planned |
| Slack, Discord | roadmap | — |
| Plans / limits / billing | **not now** — no limits enforced | — |

## The flow, from chat

1. User sends a change request in chat.
2. OpenCode builds the variant (GitHub branch, or a snippet patch for Shopify/WordPress).
3. Preview goes back to the chat (see **Previews**).
4. **Gate 1** — `[Approve] [Reject]` buttons. Approve → Flagsmith flag + metric + experiment, test goes live.
5. Results on a schedule or when the user asks ("how is it going?").
6. **Gate 2** — `[Ship it] [Not yet]`. Ship → winner to 100%, made permanent, losing variant removed.
7. Any time: "send me the report" → PDF sent as a WhatsApp document.

## Previews

- **GitHub repo + Vercel connected (Vercel OAuth in the profile):** Vercel builds the branch, we send its preview URL.
- **No Vercel:** we send screenshots (before / after) in the chat, and the same screenshots appear on the web.
- **Shopify / WordPress:** the live site URL with `?twigs_preview=<variant>` — the snippet renders that
  variant for that visitor only and records no exposure. Plus screenshots.
- **Web:** every request is a thread (like a chat thread) holding the preview, diff, gates and results.
  *The web UI for threads is not being built now — this is the agreed shape for later.*

## Account linking (chat → user) — built

1. `/connect` → **Connect WhatsApp** → `POST /api/whatsapp/link` (normal session cookie, through Next's `/api/*` rewrite).
2. API returns a 6-character code (no 0/O/1/I), single use, valid 10 minutes, plus a `wa.me` link with the code prefilled.
3. User sends the code to the bot. The bot claims it and stores `(channel, handle) → user` in `chat_links`
   (one number per user per channel; linking a new number replaces the old one).
4. Unknown sender who sends anything else → "open <PUBLIC_URL>/connect and tap Connect WhatsApp".
5. `/connect` polls `GET /api/whatsapp` until linked; **Disconnect** calls `POST /api/whatsapp/disconnect`.

## WhatsApp specifics

- Webhook: `GET /api/webhooks/whatsapp` answers Meta's verify challenge (`WHATSAPP_VERIFY_TOKEN`).
  `POST` checks `X-Hub-Signature-256` with `WHATSAPP_APP_SECRET` and rejects anything unsigned.
- Meta retries deliveries — dedupe on message id.
- Status callbacks (sent / delivered / read) arrive on the same webhook — ignore them.
- Reply buttons: max 3, title ≤ 20 characters.
- **24-hour window:** free-form messages only within 24 h of the user's last message. After that only an
  approved template. Meta accepts the send, then reports the failure later as a `failed` status with error
  `131047`; the webhook answers that by sending the template `WHATSAPP_TEMPLATE_UPDATE` (no variables, one quick
  reply such as "Show me", language `en`). Tapping it reopens the window and the brain resends what was pending.
  **Submit the template in WhatsApp Manager early — review can take hours.**
- PDF reports: `document` message from a public URL. Scheduled reports (outside the window) need a template too.

## Shopify

- Connect: Shopify OAuth from the profile (custom app, scopes to read the store and install a script).
- Install: one script tag (`exp.js`) on the storefront — via the ScriptTag API, or a theme app embed
  if ScriptTag is not allowed for the app. **Verify which at build time.**
- Variants are copy/style patches applied by the snippet from the Flagsmith flag value — no theme file edits,
  so nothing can break the live theme.
- Ship it = the winning patch becomes the flag's default at 100%. Optional later: write it into the theme.

## WordPress

- WordPress core has no OAuth and no API for editing theme files.
- Connect: install a small **Twigs plugin** (zip from the profile). Its settings page has a "Connect" field
  where the user pastes a link code — same pattern as WhatsApp linking, so we never store a WordPress password.
- The plugin only enqueues `exp.js` with the site's Flagsmith client key. Variants are snippet patches, as on Shopify.
  No PHP edits by the agent — one bad `functions.php` is a white screen.

## What OpenCode's change must contain (GitHub repos)

The variant alone is not enough — without tracking the dashboard stays at zero. Every change OpenCode makes must:

1. Add the Flagsmith JS SDK (with events enabled) using the **client-side** environment key only.
2. Give each visitor a stable anonymous ID (stored in a cookie / localStorage) and **identify before reading the flag**.
3. Read the experiment flag (`cta_<slug>`) and render the variant by its key, falling back to **control** if
   Flagsmith is unreachable.
4. Send the conversion event (`cta_click`) with the **same** identity.
5. Never include the Flagsmith admin key in the repo.

Verify exact SDK calls and minimum SDK version against Flagsmith's
"set up with a coding agent" experimentation doc before writing the OpenCode prompt.

## Open questions

- **Which site a message is about.** One WhatsApp number, several sites per user — "change the button" is
  ambiguous. Proposal: the bot keeps an *active site* per user; asks once if unset; "switch to shop.com" changes it;
  every reply names the site. *To decide.*
- **Is `twig.vertexfold.com` this repo's `apps/web` or a separate app?** Decides where the profile "Connect" UI lives.
- **Discord / Slack** — same adapter interface, later.
