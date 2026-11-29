# About this repo

A small Next.js signup page used to try changes and A/B tests.

- The page is `app/page.tsx`; the form is `app/signup-form.tsx`.
- `app/flagsmith.ts` sets up Flagsmith (`@flagsmith/flagsmith`, not the older `flagsmith` package)
  with a stable visitor id; reuse `useVisitor()` if you need it.
- A finished signup sends the `signup_completed` event. Keep it working in every version of the form.
- Run it with `pnpm dev`.
- The `twig/` directory contains the separate Twig app for integration testing. Signup-page changes belong in the project at the repository root.
