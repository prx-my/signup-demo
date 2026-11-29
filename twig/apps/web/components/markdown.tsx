import { Fragment, type ReactNode } from "react";

// Just enough markdown for the agent's replies: paragraphs, "-" / "1." lists, # headings,
// **bold** and `code`. No HTML is ever injected, so a reply can't add markup to the page.

function inline(text: string): ReactNode[] {
  return text.split(/(`[^`\n]+`|\*\*[^*\n]+\*\*)/).map((part, i) => {
    if (part.length > 2 && part.startsWith("`") && part.endsWith("`")) return <code key={i}>{part.slice(1, -1)}</code>;
    if (part.length > 4 && part.startsWith("**") && part.endsWith("**")) return <strong key={i}>{part.slice(2, -2)}</strong>;
    return <Fragment key={i}>{part}</Fragment>;
  });
}

const BULLET = /^\s*[-*]\s+/;
const NUMBER = /^\s*\d+[.)]\s+/;

export function Markdown({ text }: { text: string }) {
  const blocks = text.replace(/\r\n/g, "\n").split(/\n{2,}/).map((b) => b.trim()).filter(Boolean);
  return (
    <div className="md">
      {blocks.map((block, i) => {
        const lines = block.split("\n");
        if (lines.every((l) => BULLET.test(l))) return <ul key={i}>{lines.map((l, j) => <li key={j}>{inline(l.replace(BULLET, ""))}</li>)}</ul>;
        if (lines.every((l) => NUMBER.test(l))) return <ol key={i}>{lines.map((l, j) => <li key={j}>{inline(l.replace(NUMBER, ""))}</li>)}</ol>;
        if (/^#{1,6}\s/.test(lines[0]) && lines.length === 1) return <p key={i} className="md-h">{inline(lines[0].replace(/^#+\s*/, ""))}</p>;
        return (
          <p key={i}>
            {lines.map((l, j) => (
              <Fragment key={j}>{j > 0 && <br />}{inline(l)}</Fragment>
            ))}
          </p>
        );
      })}
    </div>
  );
}
