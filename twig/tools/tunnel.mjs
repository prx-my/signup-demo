// `pnpm tunnel`: expose this laptop's app (Next on :3000) at TUNNEL_HOSTNAME through an
// existing Cloudflare named tunnel. Outbound only: no ports are opened on the laptop.
import { spawn } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { isAbsolute, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = fileURLToPath(new URL("..", import.meta.url));
process.loadEnvFile(join(ROOT, ".env"));

// Relative paths in .env (e.g. .local/…) are relative to the repo root.
const fromRoot = (p) => (p && !isAbsolute(p) ? resolve(ROOT, p) : p);
const { TUNNEL_NAME, TUNNEL_HOSTNAME } = process.env;
const TUNNEL_CREDENTIALS = fromRoot(process.env.TUNNEL_CREDENTIALS);
const bin = fromRoot(process.env.CLOUDFLARED_BIN) || "cloudflared";
if (!TUNNEL_NAME || !TUNNEL_HOSTNAME || !TUNNEL_CREDENTIALS) {
  console.error("Set TUNNEL_NAME, TUNNEL_HOSTNAME and TUNNEL_CREDENTIALS in .env");
  process.exit(1);
}
if (!(process.env.PUBLIC_URL ?? "").includes(`https://${TUNNEL_HOSTNAME}`)) {
  console.warn(`PUBLIC_URL does not list https://${TUNNEL_HOSTNAME}; Google sign-in there will fail.`);
}

// The config lives in a temp folder so the repo never holds machine paths.
const config = join(mkdtempSync(join(tmpdir(), "le-tunnel-")), "config.yml");
writeFileSync(
  config,
  [
    `tunnel: ${TUNNEL_NAME}`,
    `credentials-file: ${TUNNEL_CREDENTIALS}`,
    "no-autoupdate: true",
    "ingress:",
    `  - hostname: ${TUNNEL_HOSTNAME}`,
    "    service: http://127.0.0.1:3000",
    "  - service: http_status:404",
    "",
  ].join("\n"),
);

console.log(`Sharing http://127.0.0.1:3000 at https://${TUNNEL_HOSTNAME}`);
const child = spawn(bin, ["--config", config, "tunnel", "run", TUNNEL_NAME], { stdio: "inherit" });
for (const sig of ["SIGINT", "SIGTERM"]) process.on(sig, () => child.kill());
child.on("exit", (code) => process.exit(code ?? 0));
