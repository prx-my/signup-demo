"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api, type GitHubStatus, type Me, type Project, type WhatsAppStatus } from "@/lib/api";
import { ChevronLeft, Plus } from "./icons";

// The left rail: each project (one per repo) with its chats nested under it, newest first,
// like a coding agent's sidebar. Below 768px it is a slim top bar with the list behind a toggle.

const STATUS: Record<string, string> = { previewing: "preview ready", published: "live" };

function ProjectList({ projects, project, chat }: { projects: Project[]; project: string; chat: string }) {
  if (!projects.length) return <p className="rail-who">No projects yet.</p>;
  return (
    <ul className="rail-list">
      {projects.map((p) => {
        const open = p.slug === project;
        return (
          <li key={p.slug} className="proj">
            <div className="proj-row">
              <Link href={`/p/${p.slug}`} className="rail-item" aria-current={open && !chat ? "page" : undefined}>
                <span className="rail-title">{p.title}{p.private && <span className="tag">private</span>}</span>
              </Link>
              <Link href={`/p/${p.slug}`} className="proj-new" aria-label={`New change in ${p.title}`} title="New change"><Plus /></Link>
            </div>
            {(p.chats?.length ?? 0) > 0 && (
              <ul className="rail-list chats">
                {p.chats!.map((c) => (
                  <li key={c.id}>
                    <Link href={`/p/${p.slug}/${c.slug}`} className="rail-item chat-item" aria-current={c.id === chat ? "page" : undefined}>
                      <span className="rail-title">{c.title}</span>
                      {STATUS[c.status] && <span className={`chat-status ${c.status}`}>{STATUS[c.status]}</span>}
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </li>
        );
      })}
    </ul>
  );
}

/** `project` / `chat` (chat id) mark where we are. */
export function Rail({ project = "", chat = "" }: { project?: string; chat?: string }) {
  const [projects, setProjects] = useState<Project[]>([]);
  const [me, setMe] = useState<Me | null>(null);
  const [gh, setGh] = useState<GitHubStatus | null>(null);
  const [wa, setWa] = useState<WhatsAppStatus | null>(null);
  const [folded, setFolded] = useState(false);
  const [open, setOpen] = useState(false);

  const loadProjects = useCallback(() => {
    api<Project[]>("/api/projects").then(setProjects).catch(() => {});
  }, []);

  useEffect(() => {
    loadProjects();
    api<Me>("/api/me").then(setMe).catch(() => {});
    api<GitHubStatus>("/api/github").then(setGh).catch(() => {});
    const loadWa = () => api<WhatsAppStatus>("/api/whatsapp").then(setWa).catch(() => {});
    loadWa();
    window.addEventListener("le:chats", loadProjects);
    window.addEventListener("le:whatsapp", loadWa); // /connect links or unlinks the number
    return () => {
      window.removeEventListener("le:chats", loadProjects);
      window.removeEventListener("le:whatsapp", loadWa);
    };
  }, [loadProjects]);

  return (
    <>
      <aside className={`rail${folded ? " folded" : ""}`}>
        <button type="button" className="rail-fold" onClick={() => setFolded((f) => !f)} aria-label={folded ? "Open the sidebar" : "Fold the sidebar"} aria-expanded={!folded}>
          <ChevronLeft />
        </button>
        <Link href="/home" className="wordmark twig-workspace-brand" aria-label="Twig home">{folded ? "T" : "Twig"}</Link>
        <Link href="/new" className="rail-new" title={folded ? "New project" : undefined}>
          <Plus />
          {!folded && "New project"}
        </Link>
        {!folded && (
          <nav aria-label="Projects and chats" className="rail-scroll scroll-slim">
            <p className="label">Projects</p>
            <ProjectList projects={projects} project={project} chat={chat} />
          </nav>
        )}
        <div className="rail-foot">
          <Link href="/connect" className="rail-link" title={folded ? "Connections" : undefined}>
            {folded ? "⌁" : gh?.connected ? `GitHub · @${gh.login}` : "Connect GitHub"}
          </Link>
          {!folded && wa?.configured && (
            <Link href="/connect" className="rail-link">{wa.connected ? `WhatsApp · ${wa.phone}` : "Connect WhatsApp"}</Link>
          )}
          {!folded && me && <span className="rail-who" title={me.email}>{me.email}</span>}
          <a href="/auth/logout" className="rail-link" title={folded ? "Sign out" : undefined}>
            {folded ? "↩" : "Sign out"}
          </a>
        </div>
      </aside>

      <header className="topbar">
        <Link href="/home" className="wordmark twig-workspace-brand" aria-label="Twig home">Twig</Link>
        <nav className="topbar-nav">
          <button type="button" className="rail-link" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
            Projects
          </button>
          <Link href="/new" className="rail-link">New</Link>
          <Link href="/connect" className="rail-link">Connections</Link>
        </nav>
        {open && (
          <div className="topbar-panel scroll-slim">
            <ProjectList projects={projects} project={project} chat={chat} />
            <div className="rail-foot">
              {me && <span className="rail-who" title={me.email}>{me.email}</span>}
              <a href="/auth/logout" className="rail-link">Sign out</a>
            </div>
          </div>
        )}
      </header>
    </>
  );
}
