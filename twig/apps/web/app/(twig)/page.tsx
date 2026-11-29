import type { Metadata } from "next";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { fetchProjects } from "@/lib/server";
import { TwigLink } from "../twig-shell";
import TwigTitle from "../twig-title";

export const metadata: Metadata = {
  title: "Twig",
  description: "A/B testing for your website.",
};

// The public landing and signed-in project entry share this URL.
export const instant = false;

export default async function Home() {
  const session = await cookies();
  if (session.has("le_session")) {
    const projects = await fetchProjects(session.toString());
    if (!projects) redirect("/auth/logout");
    if (!projects.length) redirect("/login?error=noproject");
    redirect(`/p/${projects[0].slug}`);
  }

  return (
    <main className="twig-hero" aria-labelledby="twig-title">
      <header className="twig-landing-header">
        <TwigLink href="/" className="twig-brand">Twig</TwigLink>
        <TwigLink href="/login" className="twig-text-link twig-header-action">Sign in</TwigLink>
      </header>
      <TwigTitle
        className="twig-hero-title"
        id="twig-title"
        text={"Quiet tools for\nthoughtful growth."}
        tone="ivory"
      />
      <div className="twig-hero-copy twig-arrive">
        <p>Design experiments, refine decisions, and shape better outcomes with a calm, premium workflow.</p>
        <div className="twig-actions">
          <TwigLink href="/home" className="twig-action">Get started</TwigLink>
          <TwigLink href="/how-it-works" className="twig-text-link">How it works</TwigLink>
        </div>
      </div>
    </main>
  );
}
