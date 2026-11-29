import type { ReactNode } from "react";
import TwigShell from "../twig-shell";
import "../twig.css";
import "../twig-workspace.css";

export default function TwigLayout({ children }: { children: ReactNode }) {
  return <TwigShell>{children}</TwigShell>;
}
