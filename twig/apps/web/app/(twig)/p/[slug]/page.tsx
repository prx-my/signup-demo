import { cookies } from "next/headers";
import { notFound, redirect } from "next/navigation";
import { NewChat } from "@/components/chat";
import { Rail } from "@/components/rail";
import { fetchProjects } from "@/lib/server";

// Depends on who is signed in, so it renders per request.
export const instant = false;

/** A project: start a new change. Its chats are in the sidebar. */
export default async function ProjectPage({ params }: PageProps<"/p/[slug]">) {
  const { slug } = await params;
  const projects = await fetchProjects((await cookies()).toString());
  if (!projects) redirect("/auth/logout");
  const project = projects.find((p) => p.slug === slug);
  if (!project) notFound();

  return (
    <div className="app twig-workspace">
      <Rail project={slug} />
      <NewChat key={slug} project={slug} title={project.title} />
    </div>
  );
}
