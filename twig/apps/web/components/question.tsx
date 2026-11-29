"use client";

import { useState } from "react";
import type { Question as Q } from "@/lib/api";

// The agent asking something with choices (opencode's question tool). One button per option;
// a short text box when the question allows its own answer. Questions with several parts
// are answered all at once.
export function Question({ q, canAct, onAnswer }: { q: Q; canAct: boolean; onAnswer: (answer: Record<string, string>) => Promise<void> }) {
  const [picked, setPicked] = useState<Record<string, string>>({});
  const [own, setOwn] = useState<Record<string, string>>({});
  const [sending, setSending] = useState(false);
  const single = q.fields.length === 1;

  async function send(answer: Record<string, string>) {
    setSending(true);
    await onAnswer(answer);
    setSending(false);
  }

  const choose = (key: string, value: string) => {
    if (single) return void send({ [key]: value });
    setPicked((p) => ({ ...p, [key]: value }));
  };
  const complete = q.fields.every((f) => picked[f.key] || own[f.key]?.trim());

  return (
    <div className="card question">
      <p className="label">The agent is asking</p>
      {q.fields.map((f) => (
        <fieldset key={f.key} className="q-field" disabled={!canAct || sending}>
          {f.title && <legend className="q-title">{f.title}</legend>}
          {f.description && <p>{f.description}</p>}
          <div className="q-options">
            {f.options.map((o) => (
              <button key={o.value} type="button" className={`q-option${picked[f.key] === o.value ? " on" : ""}`} onClick={() => choose(f.key, o.value)}>
                <span className="q-label">{o.label}</span>
                {o.description && <span className="q-desc">{o.description}</span>}
              </button>
            ))}
          </div>
          {f.custom && (
            <form className="q-own" onSubmit={(e) => { e.preventDefault(); const v = own[f.key]?.trim(); if (v) choose(f.key, v); }}>
              <label className="sr-only" htmlFor={`own-${q.id}-${f.key}`}>Your own answer</label>
              <input id={`own-${q.id}-${f.key}`} placeholder="Or write your own answer" value={own[f.key] ?? ""}
                onChange={(e) => setOwn((o) => ({ ...o, [f.key]: e.target.value }))} />
              <button type="submit" className="chip" disabled={!own[f.key]?.trim()}>Send</button>
            </form>
          )}
        </fieldset>
      ))}
      {!single && canAct && (
        <div className="chips">
          <button type="button" className="btn" disabled={!complete || sending}
            onClick={() => void send(Object.fromEntries(q.fields.map((f) => [f.key, picked[f.key] || own[f.key]!.trim()])))}>
            Send answers
          </button>
        </div>
      )}
    </div>
  );
}
