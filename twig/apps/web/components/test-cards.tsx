"use client";

import type { Card, Side } from "@/lib/api";

// Cards for the agent's Flagsmith tools. Two series everywhere: Current (slot 1, blue) and
// New version (slot 2, orange) — validated with the dataviz skill's checker on the white page.
// Identity never rests on colour alone: every bar is labelled and the numbers are also a table.

type Of<K extends Card["kind"]> = Extract<Card, { kind: K }>;

const pct = (x: number | null | undefined, digits = 0) => (x == null ? "—" : `${(x * 100).toFixed(digits)}%`);
const signed = (x: number | null | undefined) => (x == null ? "—" : `${x >= 0 ? "+" : "−"}${Math.abs(x * 100).toFixed(0)}%`);

function Pending({ text }: { text: string }) {
  return <div className="card"><p className="thinking">{text}</p></div>;
}

function Failed({ text }: { text: string }) {
  return <div className="card card-error"><p className="small">{text}</p></div>;
}

export function Experiment({ card }: { card: Of<"experiment"> }) {
  if (card.status === "running" || card.status === "pending") return <Pending text="Setting up the test in Flagsmith" />;
  if (card.error) return <Failed text={`Couldn't set up the test: ${card.error}`} />;
  return (
    <div className="card test">
      <p className="label">{card.state === "running" ? "Test running" : "Test ready"}</p>
      <p>
        {card.state === "running"
          ? "Half of your visitors now see the new version; the other half keep the current one."
          : "Both versions are in place. Nothing changes for visitors until the test starts."}
      </p>
      <p className="small muted">Counting: {card.event?.replaceAll("_", " ")}</p>
    </div>
  );
}

export function Visitors({ card }: { card: Of<"visitors"> }) {
  if (card.status === "running" || card.status === "pending") return <Pending text="Sending visitors through the test" />;
  if (card.error) return <Failed text={`Couldn't send visitors: ${card.error}`} />;
  return (
    <div className="card test">
      <p className="label">{card.simulated ? "Simulated visitors" : "Visitors"}</p>
      <p>
        {card.sent} visitors went through: {card.now?.visitors ?? 0} saw the current version, {card.new?.visitors ?? 0} saw the new one.
      </p>
    </div>
  );
}

const BADGE: Record<string, string> = {
  collecting: "Collecting", winner: "Clear winner", loser: "Current is better", leaning: "Leaning new",
  "leaning-current": "Leaning current", tied: "Too close to call", untrusted: "Don't trust yet",
};

function Bars({ now, next }: { now: Side; next: Side }) {
  const max = Math.max(now.rate ?? 0, next.rate ?? 0, 0.0001);
  const row = (name: string, side: Side, cls: string) => (
    <div className="bar-row" title={`${name}: ${side.conversions} of ${side.visitors} visitors (${pct(side.rate, 1)})`}>
      <span className="bar-name">{name}</span>
      <span className="bar-track"><span className={`bar ${cls}`} style={{ width: `${((side.rate ?? 0) / max) * 100}%` }} /></span>
      <span className="bar-value">{pct(side.rate, 1)}</span>
    </div>
  );
  return (
    <div className="bars" role="img" aria-label={`Success rate: current ${pct(now.rate, 1)}, new version ${pct(next.rate, 1)}`}>
      {row("Current", now, "s1")}
      {row("New version", next, "s2")}
    </div>
  );
}

export function Results({ card }: { card: Of<"results"> }) {
  if (card.status === "running" || card.status === "pending") return <Pending text="Getting the latest numbers from Flagsmith" />;
  if (card.error || !card.now || !card.new) return <Failed text={`Couldn't get the numbers: ${card.error ?? "no results yet"}`} />;
  // "signup_completed" → "signup completed"; the labels below say "success" around it, never "completed completed"
  const event = card.event?.replaceAll("_", " ") ?? "success";
  const range = card.lift_low != null && card.lift_high != null ? `likely between ${signed(card.lift_low)} and ${signed(card.lift_high)}` : "";
  return (
    <div className="card test results">
      <div className="results-head">
        <p className="label">Results</p>
        <span className={`badge b-${card.badge}`}>{BADGE[card.badge ?? "collecting"]}</span>
      </div>
      <p className="results-sentence">{card.sentence}</p>
      {card.badge === "collecting" && card.next_update_minutes != null && (
        <p className="small muted">
          Flagsmith updates these numbers every 5 minutes{card.next_update_minutes > 0 ? `; next update in about ${card.next_update_minutes} min` : ""}.
        </p>
      )}
      <dl className="tiles">
        <div><dt>Chance the new version is better</dt><dd>{pct(card.chance_to_win)}</dd></div>
        <div><dt>Change in success rate</dt><dd>{signed(card.lift)}</dd>{range && <span className="tile-note">{range}</span>}</div>
        <div><dt>Visitors so far</dt><dd>{(card.now.visitors + card.new.visitors).toLocaleString()}</dd></div>
      </dl>
      <p className="small muted">Success rate: share of visitors with “{event}”</p>
      <Bars now={card.now} next={card.new} />
      <table className="results-table">
        <thead><tr><th scope="col">Version</th><th scope="col">Visitors</th><th scope="col">Succeeded</th><th scope="col">Rate</th></tr></thead>
        <tbody>
          <tr><th scope="row">Current</th><td>{card.now.visitors}</td><td>{card.now.conversions}</td><td>{pct(card.now.rate, 1)}</td></tr>
          <tr><th scope="row">New version</th><td>{card.new.visitors}</td><td>{card.new.conversions}</td><td>{pct(card.new.rate, 1)}</td></tr>
        </tbody>
      </table>
      {!card.split_ok && <p className="small">Visitors weren&apos;t split evenly between the versions, so wait before deciding.</p>}
    </div>
  );
}

export function Shipped({ card }: { card: Of<"shipped"> }) {
  if (card.status === "running" || card.status === "pending") return <Pending text="Finishing the test" />;
  if (card.error) return <Failed text={`Couldn't finish the test: ${card.error}`} />;
  return (
    <div className="card test">
      <p className="label">Winner picked</p>
      <p>{card.winner === "new" ? "The new version now goes to every visitor." : "Every visitor keeps the current version."} The test is finished.</p>
    </div>
  );
}
