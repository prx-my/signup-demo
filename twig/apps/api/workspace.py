"""Files on disk for projects and chats: git, the project's dev server, and screenshots.

Layout under WORKSPACES (.workspaces/):
    <project>/                 the project's clone, kept at origin's default branch ("before")
    chats/<project>/<chat>/    a git worktree on the chat's own branch le/<chat> ("after")

Everything blocking runs in a thread (uvicorn --reload on Windows has no asyncio subprocesses).
"""

import asyncio
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx

SHOOT = Path(__file__).with_name("shoot.py")
SIZES = {"desktop": (1280, 800), "mobile": (390, 844)}


class WorkspaceError(Exception):
    pass


def _run(args: list[str], cwd: Path | None = None, env: dict | None = None, timeout: int = 300) -> str:
    proc = subprocess.run(args, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        raise WorkspaceError(f"{' '.join(args[:3])}…: {(proc.stderr or proc.stdout).strip()[:400]}")
    return proc.stdout.strip()


async def run(args: list[str], cwd: Path | None = None, env: dict | None = None, timeout: int = 300) -> str:
    return await asyncio.to_thread(_run, args, cwd, env, timeout)


async def git(cwd: Path, *args: str, env: dict | None = None, timeout: int = 300) -> str:
    return await run(["git", *args], cwd=cwd, env=env, timeout=timeout)


# ---------------------------------------------------------------- repos and worktrees

async def default_branch(base: Path) -> str:
    try:
        ref = await git(base, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
        return ref.removeprefix("origin/")
    except WorkspaceError:
        return "main"


async def refresh_base(base: Path, env: dict | None) -> str:
    """Bring the project's clone up to date with origin's default branch. Returns that branch."""
    await git(base, "fetch", "--quiet", "--prune", "origin", env=env)
    branch = await default_branch(base)
    await git(base, "checkout", "--quiet", "--force", "--detach", f"origin/{branch}")
    return branch


async def add_worktree(base: Path, directory: Path, branch: str, start: str) -> None:
    directory.parent.mkdir(parents=True, exist_ok=True)
    await git(base, "worktree", "add", "--quiet", "-b", branch, str(directory), start)


# ---------------------------------------------------------------- dev servers

class DevServers:
    """One running dev server per folder, started on demand and kept for later previews."""

    def __init__(self, log_dir: Path):
        self.running: dict[str, tuple[subprocess.Popen, int]] = {}
        self.locks: dict[str, asyncio.Lock] = {}
        self.log_dir = log_dir  # outside the repo folders, so publishing never commits a log

    def log_path(self, directory: Path) -> Path:
        return self.log_dir / f"{directory.parent.name}--{directory.name}.log"

    @staticmethod
    def _free_port() -> int:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            return s.getsockname()[1]

    @staticmethod
    def _package_manager(directory: Path) -> str:
        if (directory / "pnpm-lock.yaml").exists():
            return "pnpm"
        if (directory / "yarn.lock").exists():
            return "yarn"
        return "npm"

    @staticmethod
    def _installed(directory: Path) -> bool:
        """Installed = the package manager finished (it writes these last), not just a node_modules folder."""
        nm = directory / "node_modules"
        return any((nm / f).exists() for f in (".modules.yaml", ".package-lock.json", ".yarn-integrity", ".yarn-state.yml"))

    async def _install(self, directory: Path) -> None:
        if not (directory / "package.json").exists() or self._installed(directory):
            return
        pm = self._package_manager(directory)
        # --ignore-workspace: clones live inside this repo, which is a pnpm workspace itself
        cmd = {"pnpm": ["pnpm", "install", "--prefer-offline", "--ignore-workspace"], "yarn": ["yarn", "install"], "npm": ["npm", "install"]}[pm]
        await run([shutil.which(cmd[0]) or cmd[0], *cmd[1:]], cwd=directory, timeout=600)

    def _start(self, directory: Path, port: int, command: str | None) -> subprocess.Popen:
        env = {**os.environ, "PORT": str(port), "BROWSER": "none"}
        flags = subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0
        self.log_dir.mkdir(parents=True, exist_ok=True)
        log = open(self.log_path(directory), "w", encoding="utf-8", errors="replace")
        if command:
            return subprocess.Popen(command.replace("{port}", str(port)), cwd=directory, env=env, shell=True,
                                    stdout=log, stderr=subprocess.STDOUT, creationflags=flags)
        pm = self._package_manager(directory)
        scripts = json.loads((directory / "package.json").read_text(encoding="utf-8")).get("scripts", {})
        script = "dev" if "dev" in scripts else "start"
        exe = shutil.which(pm) or pm
        if pm == "npm":
            args = [exe, "run", script, "--", "--port", str(port)]
        elif pm == "pnpm":
            args = [exe, "--ignore-workspace", "run", script, "--port", str(port)]
        else:
            args = [exe, "run", script, "--port", str(port)]
        return subprocess.Popen(args, cwd=directory, env=env, stdout=log, stderr=subprocess.STDOUT, creationflags=flags)

    async def _wait(self, directory: Path, port: int, proc: subprocess.Popen, timeout: float = 300) -> None:
        deadline = time.monotonic() + timeout
        async with httpx.AsyncClient(timeout=10) as http:
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    tail = self.log_path(directory).read_text(encoding="utf-8", errors="replace")[-600:]
                    raise WorkspaceError("the dev server stopped while starting: " + tail)
                try:
                    if (await http.get(f"http://127.0.0.1:{port}/")).status_code < 500:
                        return
                except httpx.HTTPError:
                    pass
                await asyncio.sleep(1)
        raise WorkspaceError("the dev server didn't answer within 5 minutes")

    async def url(self, directory: Path, command: str | None = None) -> str:
        key = str(directory)
        async with self.locks.setdefault(key, asyncio.Lock()):
            if key in self.running and self.running[key][0].poll() is None:
                return f"http://127.0.0.1:{self.running[key][1]}"
            await self._install(directory)
            port = self._free_port()
            proc = await asyncio.to_thread(self._start, directory, port, command)
            self.running[key] = (proc, port)
            await self._wait(directory, port, proc)
            return f"http://127.0.0.1:{port}"

    def stop(self, directory: Path) -> None:
        proc, _ = self.running.pop(str(directory), (None, None))
        if proc and proc.poll() is None:
            if sys.platform == "win32":
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
                time.sleep(1)  # Windows releases the killed server's file handles a moment later
            else:
                proc.kill()

    def stop_all(self) -> None:
        for key in list(self.running):
            self.stop(Path(key))


async def screenshot(url: str, out: Path, size: str) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    width, height = SIZES[size]
    await run([sys.executable, str(SHOOT), url, str(out), str(width), str(height)], timeout=150)
