import type { Project } from "./api";

const API = process.env.API_URL ?? "http://127.0.0.1:8000";

/** The signed-in user's projects, read server-side with their cookie. null = not signed in. */
export async function fetchProjects(cookie: string): Promise<Project[] | null> {
  const res = await fetch(`${API}/api/projects`, { headers: { cookie }, cache: "no-store" });
  if (res.status === 401) return null;
  if (!res.ok) throw new Error(`projects: ${res.status}`);
  return res.json();
}
