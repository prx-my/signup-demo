import { Suspense } from "react";
import { GitHubNotice } from "@/components/github-notice";
import { Rail } from "@/components/rail";
import { RepoPicker } from "@/components/repo-picker";

export default function NewProjectPage() {
  return (
    <div className="app twig-workspace">
      <Rail />
      <main className="main">
        <div className="pagebar"><span className="muted">New project</span></div>
        <div className="scroll scroll-slim">
          <div className="page">
            <h1 className="greeting">Pick a <em>repo</em></h1>
            <Suspense><GitHubNotice /></Suspense>
            <RepoPicker />
          </div>
        </div>
      </main>
    </div>
  );
}
