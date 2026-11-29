"use client";

import { useEffect, useState } from "react";
import { useVisitor } from "./flagsmith";

const EXPERIMENT_FLAG = "signup_demo_2__short_form";

export default function SignupForm() {
  const visitor = useVisitor();
  const [done, setDone] = useState(false);
  const [variant, setVariant] = useState<string | null>(null);
  const [previewShort, setPreviewShort] = useState(false);

  // Previews pass ?variant=short so the new version can be seen before it is live.
  useEffect(() => {
    setPreviewShort(new URLSearchParams(window.location.search).get("variant") === "short");
  }, []);

  // Read the experiment once per visitor; this also records their exposure.
  useEffect(() => {
    if (!visitor) return;
    const flag = visitor.flagsmith.getExperimentFlag(EXPERIMENT_FLAG);
    setVariant(flag?.variant ?? null);
  }, [visitor]);

  const short = previewShort || variant === "short";

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    // The experiment metric: counted once per visitor who completes signup.
    visitor?.flagsmith.trackEvent("signup_completed");
    await visitor?.flagsmith.flushEvents();
    setDone(true);
  }

  if (done) return <p className="done">You&apos;re in. Check your inbox.</p>;
  if (!visitor && !previewShort) return null;

  return (
    <form onSubmit={onSubmit}>
      {short ? (
        <>
          <label>Email<input name="email" type="email" required /></label>
          <label>Password<input name="password" type="password" required /></label>
        </>
      ) : (
        <>
          <label>Full name<input name="name" required /></label>
          <label>Work email<input name="email" type="email" required /></label>
          <label>Password<input name="password" type="password" required /></label>
          <label>Company<input name="company" required /></label>
          <label>Phone<input name="phone" type="tel" required /></label>
          <label>
            Team size
            <select name="team" required defaultValue="">
              <option value="" disabled>Choose…</option>
              <option>1–10</option>
              <option>11–50</option>
              <option>51+</option>
            </select>
          </label>
        </>
      )}
      <button type="submit">Create account</button>
    </form>
  );
}
