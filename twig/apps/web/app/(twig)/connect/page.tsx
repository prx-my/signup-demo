import { Suspense } from "react";
import { Connections } from "@/components/connections";
import { GitHubNotice } from "@/components/github-notice";
import { Rail } from "@/components/rail";

export default function ConnectPage() {
  return (
    <div className="app twig-workspace">
      <Rail />
      <main className="main">
        <div className="pagebar"><span className="muted">Connections</span></div>
        <div className="scroll scroll-slim">
          <div className="page">
            <h1 className="greeting">Connections</h1>
            <p className="connect-lede">One popup each. Tokens stay on our side, and you can disconnect at any time.</p>
            <Suspense><GitHubNotice /></Suspense>
            <Connections />
          </div>
        </div>
      </main>
    </div>
  );
}
