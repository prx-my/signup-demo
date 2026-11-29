"use client";

import { useSearchParams } from "next/navigation";

// The API redirects failed sign-ins to /login?error=<code>.
const MESSAGES: Record<string, string> = {
  denied: "That Google account isn't on the team list.",
  expired: "Sign-in timed out. Try again.",
  failed: "Google sign-in failed. Try again.",
  config: "Google sign-in isn't set up yet: GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET are empty in .env.",
};

export function LoginError() {
  const code = useSearchParams().get("error");
  if (!code) return null;
  return (
    <p role="alert" className="form-error">
      {MESSAGES[code] ?? MESSAGES.failed}
    </p>
  );
}
