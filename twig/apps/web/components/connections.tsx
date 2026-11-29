"use client";

import { useEffect, useState } from "react";
import { api, type GitHubStatus, type WhatsAppCode, type WhatsAppStatus } from "@/lib/api";

// Connections, one row each (after recruit's /connect). GitHub and WhatsApp are connectable today;
// the other rows say plainly how they're handled instead of showing dead buttons.
export function Connections() {
  const [gh, setGh] = useState<GitHubStatus | null>(null);
  const [busy, setBusy] = useState(false);

  const load = () => api<GitHubStatus>("/api/github").then(setGh).catch(() => setGh(null));
  useEffect(() => {
    void load();
  }, []);

  async function disconnect() {
    setBusy(true);
    await api("/api/github/disconnect", { method: "POST" }).catch(() => {});
    await load();
    setBusy(false);
  }

  return (
    <ul className="connect-list">
      <li className="connect-item">
        <div>
          <strong>GitHub</strong>
          <span className="connect-note">
            {gh?.connected
              ? `Connected as @${gh.login}. The agent opens branches in your repos as you.`
              : gh?.expired
                ? `@${gh.login}'s access expired. Connect again to keep working.`
                : "Pick the repos you want to test changes on. The agent works on branches, never on main."}
          </span>
        </div>
        <div className="connect-actions-row">
          <span className={`connect-state${gh?.connected ? " on" : ""}`}>{gh?.connected ? "Connected" : "Not connected"}</span>
          {gh?.connected ? (
            <button type="button" className="chip" onClick={disconnect} disabled={busy}>Disconnect</button>
          ) : (
            <a className="btn" href="/auth/github?next=/connect">Connect GitHub</a>
          )}
        </div>
      </li>
      <WhatsAppRow />
      <li className="connect-item">
        <div>
          <strong>Flagsmith</strong>
          <span className="connect-note">Handled for you: experiments run in the team&apos;s Flagsmith, so you don&apos;t need an account.</span>
        </div>
        <span className="connect-state on">Managed</span>
      </li>
      <li className="connect-item">
        <div>
          <strong>Vercel</strong>
          <span className="connect-note">Preview links for your own repos come with the Vercel connection, next on the plan.</span>
        </div>
        <span className="connect-state">Not yet</span>
      </li>
    </ul>
  );
}

// WhatsApp links by code: we show a short code, the user sends it to the bot from their phone,
// and the bot ties that number to this account. The row checks back until the link lands.
function WhatsAppRow() {
  const [wa, setWa] = useState<WhatsAppStatus | null>(null);
  const [code, setCode] = useState<WhatsAppCode | null>(null);
  const [busy, setBusy] = useState(false);

  const load = () => api<WhatsAppStatus>("/api/whatsapp").then(setWa).catch(() => setWa(null));
  useEffect(() => {
    void load();
  }, []);

  useEffect(() => {
    if (!code) return;
    const poll = setInterval(async () => {
      const next = await api<WhatsAppStatus>("/api/whatsapp").catch(() => null);
      if (next?.connected) {
        setWa(next);
        setCode(null);
        window.dispatchEvent(new Event("le:whatsapp"));
      }
    }, 3000);
    const expire = setTimeout(() => setCode(null), code.minutes * 60_000);
    return () => {
      clearInterval(poll);
      clearTimeout(expire);
    };
  }, [code]);

  async function start() {
    setBusy(true);
    setCode(await api<WhatsAppCode>("/api/whatsapp/link", { method: "POST" }).catch(() => null));
    setBusy(false);
  }

  async function disconnect() {
    setBusy(true);
    await api("/api/whatsapp/disconnect", { method: "POST" }).catch(() => {});
    await load();
    window.dispatchEvent(new Event("le:whatsapp"));
    setBusy(false);
  }

  return (
    <li className="connect-item">
      <div>
        <strong>WhatsApp</strong>
        <span className="connect-note" aria-live="polite">
          {wa?.connected ? (
            `Linked to ${wa.phone}. Ask for changes and approve tests from WhatsApp.`
          ) : code ? (
            <>
              Send <span className="connect-code">{code.code}</span> to {code.number ?? "the Twigs number"} on WhatsApp
              within {code.minutes} minutes. This page updates when it&apos;s linked.
            </>
          ) : wa && !wa.configured ? (
            "The WhatsApp number isn't set up on this server yet."
          ) : (
            "Ask for changes, see previews and approve tests from WhatsApp."
          )}
        </span>
      </div>
      <div className="connect-actions-row">
        <span className={`connect-state${wa?.connected ? " on" : ""}`}>
          {wa?.connected ? "Connected" : code ? "Waiting" : "Not connected"}
        </span>
        {wa?.connected ? (
          <button type="button" className="chip" onClick={disconnect} disabled={busy}>Disconnect</button>
        ) : code?.open_url ? (
          <a className="btn" href={code.open_url} target="_blank" rel="noreferrer">Open WhatsApp</a>
        ) : (
          wa?.configured && !code && (
            <button type="button" className="btn" onClick={start} disabled={busy}>Connect WhatsApp</button>
          )
        )}
      </div>
    </li>
  );
}
