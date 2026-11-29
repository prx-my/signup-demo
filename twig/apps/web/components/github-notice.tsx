"use client";

import { useSearchParams } from "next/navigation";

// The API sends people back with ?github=<result> after the GitHub popup.
const MESSAGES: Record<string, { text: string; ok?: boolean }> = {
  connected: { text: "GitHub is connected.", ok: true },
  denied: { text: "GitHub access was not granted." },
  expired: { text: "That GitHub sign-in timed out. Try again." },
  failed: { text: "GitHub could not be connected. Try again." },
  unconfigured: { text: "GitHub isn't set up on this server yet (GITHUB_CLIENT_ID / GITHUB_CLIENT_SECRET)." },
};

export function GitHubNotice() {
  const code = useSearchParams().get("github");
  const m = code ? MESSAGES[code] : null;
  if (!m) return null;
  return (
    <p role="status" className={m.ok ? "notice ok" : "notice"}>
      {m.text}
    </p>
  );
}
