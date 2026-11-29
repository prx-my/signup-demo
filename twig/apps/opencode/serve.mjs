// Runs `opencode serve` for the app, on localhost only, with a password.
// Config comes from the shared repo-root .env. Started by `pnpm dev`.
import { spawn, spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

try {
  process.loadEnvFile("../../.env");
} catch {
  console.error("no ../../.env — copy .env.example to .env first");
  process.exit(1);
}

const url = new URL(process.env.OPENCODE_URL ?? "http://127.0.0.1:4097");
const password = process.env.OPENCODE_PASSWORD;
if (!password) {
  console.error("OPENCODE_PASSWORD is empty in .env");
  process.exit(1);
}

function findOpencode() {
  if (process.env.OPENCODE_BIN) return process.env.OPENCODE_BIN;
  const npmGlobal = join(
    process.env.APPDATA ?? join(homedir(), "AppData", "Roaming"),
    "npm/node_modules/@opencode/cli/bin/opencode.exe",
  );
  if (existsSync(npmGlobal)) return npmGlobal;
  const which = spawnSync(process.platform === "win32" ? "where" : "which", ["opencode"], {
    encoding: "utf8",
  });
  return which.status === 0 ? which.stdout.split(/\r?\n/)[0].trim() : "opencode";
}

const bin = findOpencode();
console.log(`opencode: ${bin} on ${url.host}`);

const child = spawn(bin, ["serve", "--hostname", url.hostname, "--port", url.port || "4097"], {
  env: {
    ...process.env,
    // opencode v2: Basic auth user is always "opencode".
    OPENCODE_SERVER_PASSWORD: password,
    // Our own config folder (apps/opencode/config/opencode/opencode.json), so the app's agent
    // doesn't pick up the host's personal MCP servers and settings. Logins and model keys
    // live in the data folder, which stays shared.
    XDG_CONFIG_HOME: join(import.meta.dirname, "config"),
  },
  stdio: "inherit",
});

for (const sig of ["SIGINT", "SIGTERM"]) process.on(sig, () => child.kill());
child.on("exit", (code) => process.exit(code ?? 0));
