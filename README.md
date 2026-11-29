# Signup demo and Twig

The repository root runs the signup page used as a target for Twig changes and A/B tests. Run `pnpm install` and `pnpm dev` at the root to run that page on its own.

## Run Twig against this repo

1. Clone this repo and enter the `twig` directory.
2. Put the team's test `.env` in `twig/.env` using [the example](twig/.env.example) as a reference. On a fresh test instance, set `SEED_REPO=https://github.com/prx-my/signup-demo.git` to preload this signup page. Use test credentials, a test Flagsmith project, and a separate workspace directory if this machine also runs production.
3. Run `pnpm install --frozen-lockfile` and `pnpm dev` from `twig`. Once the web app, API, and OpenCode are running, open [localhost:3000](http://localhost:3000). See [Twig's setup guide](twig/docs/setup.md) for OAuth callbacks and OpenCode setup.
4. Sign in and connect GitHub from Twig to test publishing a preview branch. Live preview URLs depend on the signup page's hosting provider. Use the test Flagsmith and WhatsApp settings to exercise those connections.

Twig and the signup page can run together by starting the signup page with `pnpm dev --port 3005` from the repository root.

The root build ignores `twig/`: `tsconfig.json` excludes it, so `pnpm build` and the Vercel deploy only type-check the signup page. Keep that exclude when editing `tsconfig.json`.
