"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { api, type GitHubStatus, type Repo } from "@/lib/api";

const ago = (iso: string | null) => {
  if (!iso) return "";
  const days = Math.floor((Date.now() - new Date(iso).getTime()) / 86_400_000);
  return days < 1 ? "today" : days === 1 ? "yesterday" : days < 30 ? `${days} days ago` : new Date(iso).toLocaleDateString();
};

// New project = one of your GitHub repos. Not connected yet → one button to connect.
export function RepoPicker() {
  const router = useRouter();
  const [gh, setGh] = useState<GitHubStatus | null>(null);
  const [repos, setRepos] = useState<Repo[] | null>(null);
  const [q, setQ] = useState("");
  const [adding, setAdding] = useState<string | null>(null);
  const [err, setErr] = useState("");

  useEffect(() => {
    api<GitHubStatus>("/api/github")
      .then((s) => {
        setGh(s);
        if (s.connected) return api<Repo[]>("/api/github/repos").then(setRepos);
      })
      .catch((e) => setErr(e.message));
  }, []);

  const shown = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return (repos ?? []).filter((r) => !needle || r.full_name.toLowerCase().includes(needle) || (r.description ?? "").toLowerCase().includes(needle));
  }, [repos, q]);

  async function add(repo: Repo) {
    if (repo.project) return router.push(`/p/${repo.project}`);
    setAdding(repo.full_name);
    setErr("");
    try {
      const { slug } = await api<{ slug: string }>("/api/projects", { method: "POST", body: JSON.stringify({ repo: repo.full_name }) });
      router.push(`/p/${slug}`);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not add that repo.");
      setAdding(null);
    }
  }

  if (!gh) return <p className="thinking">{err || "Loading"}</p>;

  if (!gh.connected) {
    return (
      <div className="card">
        <p className="label">Step 1</p>
        <p>Connect GitHub so you can pick a repo. The agent will work on branches in it as you, and nothing reaches your visitors until you approve it.</p>
        <div className="chips">
          <a className="btn" href="/auth/github?next=/new">Connect GitHub</a>
        </div>
      </div>
    );
  }

  return (
    <div className="picker">
      <div className="input-card">
        <label htmlFor="repo-search" className="sr-only">Search your repos</label>
        <input id="repo-search" type="search" placeholder={`Search @${gh.login}'s repos`} value={q} onChange={(e) => setQ(e.target.value)} autoFocus />
      </div>
      {err && <p className="composer-error" role="alert">{err}</p>}
      {!repos ? (
        <p className="thinking">Loading your repos</p>
      ) : shown.length === 0 ? (
        <p className="muted small">No repos match.</p>
      ) : (
        <ul className="repo-list scroll-slim">
          {shown.map((r) => (
            <li key={r.full_name}>
              <button type="button" className="repo" disabled={!r.can_push || adding !== null} onClick={() => void add(r)}>
                <span className="repo-name">
                  {r.full_name}
                  {r.private && <span className="tag">private</span>}
                </span>
                {r.description && <span className="repo-line">{r.description}</span>}
                <span className="repo-meta">
                  {adding === r.full_name ? "Adding…" : r.project ? "Already a project — open it" : r.can_push ? `Updated ${ago(r.pushed_at)}` : "Read-only: you can't push here"}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
