// Shapes the API returns, and one fetch helper that sends signed-out users back to /login.

export type ChatSummary = { id: string; slug: string; title: string; status: string; updated_at: string };
export type Project = { slug: string; title: string; repo: string; private?: boolean; chats?: ChatSummary[] };
export type Tool = { name: string; status: "pending" | "running" | "completed" | "error" | string; target: string | null };
type Shots = { before: Record<"desktop" | "mobile", string>; after: Record<"desktop" | "mobile", string> };
// Cards are drawn from the agent's calls to our tools (show_preview → preview, publish → live).
export type Card =
  | { kind: "preview"; status: string; n?: number; path?: string; summary?: string; shots?: Shots; error?: string }
  | { kind: "live"; status: string; branch?: string; live_url?: string | null; github_url?: string; state?: string; error?: string }
  | { kind: "experiment"; status: string; state?: "ready" | "running"; flag?: string; variant?: string; event?: string; hypothesis?: string; error?: string }
  | { kind: "visitors"; status: string; sent?: number; simulated?: boolean; now?: Tally; new?: Tally; error?: string }
  | ({ kind: "results"; status: string; error?: string; event?: string; updated_now?: boolean; next_update_minutes?: number } & Partial<Results>)
  | { kind: "shipped"; status: string; winner?: "new" | "current"; error?: string };
export type Tally = { visitors: number; conversions: number };
export type Side = { visitors: number; conversions: number; rate: number | null };
export type Results = {
  badge: "collecting" | "winner" | "loser" | "leaning" | "leaning-current" | "tied" | "untrusted";
  sentence: string;
  now: Side;
  new: Side;
  chance_to_win: number | null;
  lift: number | null;
  lift_low: number | null;
  lift_high: number | null;
  split_ok: boolean;
  as_of: string | null;
};
export type Message = { id: string; who: "you" | "bot"; text: string; tools?: Tool[]; cards?: Card[]; error?: string };
export type Permission = { id: string; action: string; resources: string[]; message?: string | null };
export type ChatMeta = {
  id: string;
  slug: string;
  title: string;
  project: string;
  project_title: string;
  status: string;
  live_url: string | null;
  branch: string | null;
  owner: string;
  can_write: boolean;
};
export type QuestionField = {
  key: string;
  title: string | null;
  description: string | null;
  options: { value: string; label: string; description: string | null }[];
  custom: boolean;
  multiple: boolean;
};
export type Question = { id: string; fields: QuestionField[] };
export type ExperimentState = {
  flag: string;
  variant: string;
  event: string;
  status: "ready" | "running" | "shipped";
  results: (Results & { next_update_minutes?: number }) | null;
  updated_at: string;
};
export type Chat = {
  chat?: ChatMeta;
  messages: Message[];
  permissions: Permission[];
  questions?: Question[];
  experiment?: ExperimentState | null; // kept fresh by the server, pushed over the event stream
  busy: boolean;
};

/** Tell the sidebar its chat list changed (new chat, new title). */
export const chatsChanged = () => window.dispatchEvent(new Event("le:chats"));
export type Me = { email: string; name?: string | null; picture?: string | null };

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: { "content-type": "application/json", ...(init?.headers ?? {}) },
  });
  if (res.status === 401) {
    window.location.href = "/auth/logout";
    throw new Error("signed out");
  }
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw new Error(body?.detail ?? `Request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}

export type WhatsAppStatus = { configured: boolean; connected: boolean; phone?: string | null; since?: string | null };
export type WhatsAppCode = { code: string; minutes: number; number: string | null; open_url: string | null };
export type GitHubStatus = { configured: boolean; connected: boolean; expired?: boolean; login?: string; since?: string };
export type Repo = {
  full_name: string;
  name: string;
  private: boolean;
  description: string | null;
  pushed_at: string | null;
  can_push: boolean;
  project: string | null;
};
