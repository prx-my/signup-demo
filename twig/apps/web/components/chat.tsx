"use client";

import { useRouter } from "next/navigation";
import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import { api, chatsChanged, type Card, type Chat as ChatData, type Message, type Tool } from "@/lib/api";
import { Live, Preview } from "./cards";
import { ArrowUp, Square } from "./icons";
import { Markdown } from "./markdown";
import { StageRail } from "./stage-rail";
import { Experiment, Results, Shipped, Visitors } from "./test-cards";
import { Question } from "./question";

// A chat is one change request. The conversation lives in its opencode session (the API reads
// it back); live progress arrives over one event stream and the thread is re-read whenever a
// step finishes. Cards are drawn from the agent's calls to our tools; the app adds no script.

const SUGGESTIONS = [
  { title: "Make the signup form shorter", line: "Fewer fields, faster to finish", prompt: "The signup form asks for too much. Can you make it shorter?" },
  { title: "Change the headline", line: "Say what people get, in fewer words", prompt: "Can you make the headline on the main page clearer about what people get?" },
  { title: "Make the main button stand out", line: "Bigger, clearer call to action", prompt: "Can you make the main button stand out more?" },
];

const EMPTY: ChatData = { messages: [], permissions: [], busy: false };

function Text({ text }: { text: string }) {
  return (
    <>
      {text.split(/(`[^`\n]+`)/).map((part, i) =>
        part.startsWith("`") && part.endsWith("`") && part.length > 2 ? <code key={i}>{part.slice(1, -1)}</code> : <Fragment key={i}>{part}</Fragment>,
      )}
    </>
  );
}

// Paths come back absolute (…\.workspaces\chats\<project>\<chat>\app\page.tsx); show them from the repo root.
const shortTarget = (t: string | null) =>
  t ? t.replace(/^.*?[\\/]\.workspaces[\\/](chats[\\/][^\\/]+[\\/])?[^\\/]+[\\/]/, "").replaceAll("\\", "/") : "";

function Steps({ tools }: { tools: Tool[] }) {
  return (
    <details className="steps-box">
      <summary>{tools.length === 1 ? "1 step" : `${tools.length} steps`}</summary>
      <ul className="steps">
        {tools.map((t, i) => (
          <li key={i} className={`step ${t.status === "error" ? "failed" : t.status}`}>
            <span className="dot" aria-hidden />
            <b>{t.name}</b>
            <span>{shortTarget(t.target)}</span>
          </li>
        ))}
      </ul>
    </details>
  );
}

function Composer({ value, onChange, onSend, onStop, busy, sending, placeholder, err, disabled, inputRef }: {
  value: string;
  onChange: (v: string) => void;
  onSend: () => void;
  onStop?: () => void;
  busy: boolean;
  sending: boolean;
  placeholder: string;
  err: string;
  disabled?: string;
  inputRef?: React.RefObject<HTMLTextAreaElement | null>;
}) {
  if (disabled) return <div className="composer"><p className="hint">{disabled}</p></div>;
  return (
    <form className="composer" onSubmit={(e) => { e.preventDefault(); onSend(); }}>
      <p className="composer-error" role="alert">{err}</p>
      <div className="input-card">
        <label htmlFor="prompt" className="sr-only">Message the agent</label>
        <textarea
          id="prompt"
          ref={inputRef}
          rows={1}
          value={value}
          placeholder={placeholder}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              onSend();
            }
          }}
        />
        {busy && onStop ? (
          <button type="button" className="send" onClick={onStop} aria-label="Stop the agent"><Square /></button>
        ) : (
          <button type="submit" className="send" disabled={!value.trim() || sending} aria-label="Send"><ArrowUp /></button>
        )}
      </div>
      <p className="hint">Nothing reaches your real site until you approve it.</p>
    </form>
  );
}

/** /p/<project>: start a new change. */
export function NewChat({ project, title }: { project: string; title: string }) {
  const router = useRouter();
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [err, setErr] = useState("");

  async function start(over?: string) {
    const t = (over ?? text).trim();
    if (!t || sending) return;
    setSending(true);
    setErr("");
    try {
      const { slug } = await api<{ id: string; slug: string }>(`/api/projects/${project}/chats`, { method: "POST", body: JSON.stringify({ text: t }) });
      chatsChanged();
      router.push(`/p/${project}/${slug}`);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not start that. Try again.");
      setSending(false);
    }
  }

  return (
    <main className="main">
      <div className="pagebar"><span className="muted">{title}</span></div>
      <div className="center">
        <h1 className="greeting">What should we <em>change</em>?</h1>
        <Composer value={text} onChange={setText} onSend={() => void start()} busy={false} sending={sending}
          placeholder={sending ? "Getting a fresh copy of your site ready…" : "Describe a change in your own words…"} err={err} />
        <ul className="suggestions">
          {SUGGESTIONS.map((s) => (
            <li key={s.title}>
              <button type="button" disabled={sending} onClick={() => void start(s.prompt)}>
                <span className="s-title">{s.title}</span>
                <span className="s-line">{s.line}</span>
              </button>
            </li>
          ))}
        </ul>
      </div>
    </main>
  );
}

/** /p/<project>/<title-slug>-<id>: one change request. */
export function Chat({ chatId, project }: { chatId: string; project: string }) {
  const [chat, setChat] = useState<ChatData>(EMPTY);
  const [loaded, setLoaded] = useState(false);
  const [live, setLive] = useState<Record<string, string>>({}); // streamed text per assistant message, until re-read
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [err, setErr] = useState("");
  const box = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const lastSlug = useRef<string | null>(null);
  const base = `/api/chats/${chatId}`;

  const load = useCallback(async () => {
    try {
      const data = await api<ChatData>(base);
      setChat(data);
      setLive((l) => Object.fromEntries(Object.entries(l).filter(([id]) => !data.messages.some((m) => m.id === id && m.text))));
      // opencode names the chat after the first reply: keep the URL and sidebar in step
      const mark = data.chat ? `${data.chat.slug}|${data.chat.status}` : null;
      if (data.chat && mark !== lastSlug.current) {
        if (lastSlug.current !== null) chatsChanged(); // new title or status: refresh the sidebar
        lastSlug.current = mark;
        const want = `/p/${project}/${data.chat.slug}`;
        if (window.location.pathname !== want) window.history.replaceState(null, "", want);
      }
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not load the chat.");
    } finally {
      setLoaded(true);
    }
  }, [base, project]);

  const refresh = useCallback((delay = 400) => {
    if (timer.current) return;
    timer.current = setTimeout(() => {
      timer.current = null;
      void load();
    }, delay);
  }, [load]);

  useEffect(() => {
    refresh(0);
    const es = new EventSource(`${base}/events`);
    es.onopen = () => refresh();
    es.onmessage = (e) => {
      const ev = JSON.parse(e.data) as { type: string; message?: string; text?: string };
      if (ev.type === "delta" && ev.message) {
        setLive((l) => ({ ...l, [ev.message!]: (l[ev.message!] ?? "") + (ev.text ?? "") }));
        setChat((c) => (c.busy ? c : { ...c, busy: true }));
      } else {
        refresh();
      }
    };
    return () => {
      es.close();
      if (timer.current) clearTimeout(timer.current);
      timer.current = null;
    };
  }, [base, refresh]);

  useEffect(() => {
    box.current?.scrollTo({ top: box.current.scrollHeight, behavior: "smooth" });
  }, [chat.messages.length, live, chat.busy]);

  async function send(over?: string) {
    const t = (over ?? text).trim();
    if (!t || sending || chat.busy) return;
    setSending(true);
    setErr("");
    if (over === undefined) setText("");
    setChat((c) => ({ ...c, busy: true, messages: [...c.messages, { id: `local-${Date.now()}`, who: "you", text: t }] }));
    try {
      await api(`${base}/messages`, { method: "POST", body: JSON.stringify({ text: t }) });
      refresh();
    } catch (e) {
      if (over === undefined) setText(t);
      setErr(e instanceof Error ? e.message : "Could not send that. Try again.");
      void load();
    } finally {
      setSending(false);
    }
  }

  async function stop() {
    await api(`${base}/stop`, { method: "POST" }).catch(() => {});
    refresh();
  }

  async function reply(formId: string, answer: Record<string, string>) {
    await api(`${base}/answer/${formId}`, { method: "POST", body: JSON.stringify({ answer }) }).catch((e) => setErr(e.message));
    refresh();
  }

  async function answer(id: string, decision: "once" | "reject") {
    await api(`${base}/permission/${id}`, { method: "POST", body: JSON.stringify({ decision }) }).catch((e) => setErr(e.message));
    refresh();
  }

  const meta = chat.chat;
  const canWrite = meta?.can_write ?? false;
  const shown = new Set(chat.messages.map((m) => m.id));
  const streaming = Object.entries(live).filter(([id, t]) => t && !shown.has(id));
  // only the newest preview gets the Approve / Change buttons, and only until it's been published
  const newest = [...chat.messages].reverse().find((m) => m.cards?.some((c) => c.kind === "live" || (c.kind === "preview" && c.shots)));
  const lastPreview = newest?.cards?.some((c) => c.kind === "live") ? undefined : newest?.id;

  const lastResults = [...chat.messages].reverse().find((m) => m.cards?.some((c) => c.kind === "results"))?.id;

  const card = (m: Message, c: Card, i: number) =>
    c.kind === "preview" ? (
      <Preview key={i} card={c} latest={m.id === lastPreview && !chat.busy} canAct={canWrite}
        onApprove={() => void send("Looks good. Please publish it.")}
        onChange={() => { input.current?.focus(); setText("Can you change "); }} />
    ) : c.kind === "live" ? (
      <Live key={i} card={c} liveUrl={meta?.live_url ?? null} />
    ) : c.kind === "experiment" ? (
      <Experiment key={i} card={c} />
    ) : c.kind === "visitors" ? (
      <Visitors key={i} card={c} />
    ) : c.kind === "results" ? (
      // the newest results card follows the server's latest numbers; older ones stay as they were said
      <Results key={i} card={m.id === lastResults && chat.experiment?.results ? { ...c, ...chat.experiment.results } : c} />
    ) : (
      <Shipped key={i} card={c} />
    );

  return (
    <>
    <main className="main">
      <div className="pagebar">
        <span className="muted crumbs">{meta ? <>{meta.project_title} <span aria-hidden>/</span> {meta.title}</> : " "}</span>
        {meta?.live_url && <a className="rail-link" href={meta.live_url} target="_blank" rel="noreferrer">Live preview ↗</a>}
      </div>
      <div className="scroll scroll-slim" ref={box}>
        <div className="thread" aria-live="polite">
          {!loaded && <p className="thinking">Loading</p>}
          {meta && !canWrite && <p className="notice">You&apos;re viewing {meta.owner}&apos;s chat. Only they can reply.</p>}
          {chat.messages.map((m) =>
            m.who === "you" ? (
              <p key={m.id} className="you"><Text text={m.text} /></p>
            ) : (
              <div key={m.id} className="bot">
                {m.tools && m.tools.length > 0 && <Steps tools={m.tools} />}
                {(m.text || live[m.id]) && <Markdown text={m.text || live[m.id]} />}
                {m.cards?.map((c, i) => card(m, c, i))}
                {m.error && <p className="small" style={{ color: "var(--danger)" }}>{m.error}</p>}
              </div>
            ),
          )}
          {streaming.map(([id, t]) => (
            <div key={id} className="bot"><Markdown text={t} /></div>
          ))}
          {chat.permissions.map((p) => (
            <div key={p.id} className="card">
              <p className="label">The agent is asking</p>
              <p>{p.message || `Allow ${p.action}?`}</p>
              {p.resources.length > 0 && <p className="small muted">{p.resources.map(shortTarget).join(", ")}</p>}
              {canWrite && (
                <div className="chips">
                  <button type="button" className="btn" onClick={() => void answer(p.id, "once")}>Allow</button>
                  <button type="button" className="chip" onClick={() => void answer(p.id, "reject")}>Don&apos;t allow</button>
                </div>
              )}
            </div>
          ))}
          {chat.questions?.map((q) => <Question key={q.id} q={q} canAct={canWrite} onAnswer={(a) => reply(q.id, a)} />)}
          {chat.busy && streaming.length === 0 && !chat.permissions.length && !chat.questions?.length && <p className="thinking">Working on it</p>}
        </div>
      </div>
      <Composer value={text} onChange={setText} onSend={() => void send()} onStop={stop} busy={chat.busy} sending={sending}
        placeholder="Reply, or ask for something different" err={err} inputRef={input}
        disabled={meta && !canWrite ? "Viewing only" : undefined} />
    </main>
    {loaded && <StageRail chat={chat} />}
    </>
  );
}
