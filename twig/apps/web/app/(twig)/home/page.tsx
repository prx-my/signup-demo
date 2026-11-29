import type { Metadata } from "next";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { NewChat } from "@/components/chat";
import { Rail } from "@/components/rail";
import { fetchProjects } from "@/lib/server";
import { TwigLink } from "../../twig-shell";

export const metadata: Metadata = { title: "Home · Twig" };
export const instant = false;

export default async function TwigHome() {
  const session = await cookies();
  if (session.has("le_session")) {
    const projects = await fetchProjects(session.toString());
    if (!projects) redirect("/auth/logout");
    const project = projects[0];

    return (
      <div className="app twig-workspace">
        <Rail project={project?.slug} />
        {project ? <NewChat project={project.slug} title={project.title} /> : (
          <main className="main">
            <div className="pagebar"><span className="muted">Home</span></div>
            <div className="page">
              <h1 className="greeting">Start with a project.</h1>
              <TwigLink href="/new" className="btn">New project</TwigLink>
            </div>
          </main>
        )}
      </div>
    );
  }

  return (
    <div className="twig-home-layout">
      <aside className="twig-home-sidebar" aria-label="Sidebar">
        <TwigLink href="/" className="twig-brand">Twig</TwigLink>
      </aside>
      <main className="twig-home-content" aria-labelledby="twig-home-title">
        <h1 id="twig-home-title" className="twig-arrive">Home</h1>
        <p className="twig-home-intro twig-arrive">Sign in to open your projects and start an experiment.</p>
        <TwigLink href="/login" className="twig-workspace-entry twig-arrive">Sign in</TwigLink>
      </main>
    </div>
  );
}
