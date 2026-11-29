"""The agent's Flagsmith tools: set up a test, start it, send visitors, read results, ship the winner.

Each app project has its own environment in the team's Flagsmith project; each chat has at
most one experiment. Every tool returns a card the chat draws.
"""

import asyncio
import json
import math
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import mcp_server
from db import DB
from flagsmith_client import Flagsmith, FlagsmithError, simulate

FLAG_NAME = re.compile(r"^[a-z0-9_]{2,40}$")
REFRESH_EVERY = 300   # Flagsmith recalculates results at most once every 5 minutes
SETTLE = 45           # seconds for simulated visitors' events to reach Flagsmith


def _when(stamp: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(stamp.replace("Z", "+00:00")) if stamp else None
    except ValueError:
        return None


def _verdict(n_new: int, n_now: int, chance: float | None) -> tuple[str, str]:
    """A badge and one plain sentence from the numbers (Flagsmith needs ≥50 visitors and ≥5 conversions per version)."""
    if chance is None or min(n_new, n_now) < 50:
        return "collecting", "Still collecting visitors before the numbers mean anything."
    if chance >= 0.95:
        return "winner", "The new version is the clear winner."
    if chance <= 0.05:
        return "loser", "The current version is clearly better."
    if chance >= 0.8:
        return "leaning", "The new version is ahead, but it isn't certain yet."
    if chance <= 0.2:
        return "leaning-current", "The current version is ahead, but it isn't certain yet."
    return "tied", "Too close to call so far."


def summarize(raw: dict, variant_key: str) -> dict:
    """Flagsmith's results payload → the numbers a beginner needs."""
    payload = (raw.get("results") or {}).get("payload") or {}
    metric = (payload.get("metrics") or [{}])[0]
    variants = metric.get("variants") or {}
    now, new = variants.get("control", {}), variants.get(variant_key, {})
    inf = (metric.get("inference") or {}).get(variant_key) or {}
    n_now, n_new = int(now.get("n", 0)), int(new.get("n", 0))
    c_now, c_new = int(now.get("sum", 0)), int(new.get("sum", 0))
    chance = inf.get("chance_to_win")
    badge, sentence = _verdict(n_new, n_now, chance)
    srm = payload.get("srm_p_value")
    split_ok = srm is None or srm >= 0.01  # a lopsided split means the numbers can't be trusted
    if not split_ok:
        badge, sentence = "untrusted", "Visitors weren't split evenly, so these numbers can't be trusted yet."
    timeline = [
        {"at": p["bucket"], "now": (p.get("converted_identities") or {}).get("control", 0),
         "new": (p.get("converted_identities") or {}).get(variant_key, 0)}
        for p in ((metric.get("conversions_timeseries") or {}).get("points") or [])
    ]
    exposures = [
        {"at": p["bucket"], "now": (p.get("new_identities") or {}).get("control", 0),
         "new": (p.get("new_identities") or {}).get(variant_key, 0)}
        for p in ((payload.get("exposures_timeseries") or {}).get("points") or [])
    ]
    return {
        "badge": badge, "sentence": sentence,
        "now": {"visitors": n_now, "conversions": c_now, "rate": c_now / n_now if n_now else None},
        "new": {"visitors": n_new, "conversions": c_new, "rate": c_new / n_new if n_new else None},
        "chance_to_win": chance, "lift": inf.get("lift"), "lift_low": inf.get("ci_low"), "lift_high": inf.get("ci_high"),
        "split_ok": split_ok, "final": bool((raw.get("results") or {}).get("is_final")),
        "as_of": (raw.get("results") or {}).get("as_of"),
        "conversions_over_time": timeline, "visitors_over_time": exposures,
    }


class ExperimentTools:
    def __init__(self, db: DB, fs: Flagsmith | None):
        self.db, self.fs = db, fs
        self.simulated: dict[str, float] = {}   # chat id → when visitors were last sent

    def _need(self) -> Flagsmith:
        if not self.fs:
            raise ValueError("Flagsmith isn't set up on this server (FLAGSMITH_API_KEY / FLAGSMITH_PROJECT_ID)")
        return self.fs

    def _chat(self, chat_id: str) -> tuple[dict, dict]:
        chat = self.db.chat(chat_id)
        if not chat:
            raise ValueError("this tool only works inside a Laughing Engine chat")
        return chat, self.db.project(chat["project"])

    async def environment(self, project: dict, chat: dict) -> dict:
        """The app project's Flagsmith environment: reuse the one its repo is bound to, else create one."""
        known = self.db.flagsmith_env(project["slug"])
        if known:
            return known
        fs = self._need()
        envs = await fs.environments()
        bound = Path(chat["directory"]) / "flagsmith.json"  # the Flagsmith CLI's binding file
        if bound.exists():
            try:
                cfg = json.loads(bound.read_text(encoding="utf-8"))
                env = next((e for e in envs if e["api_key"] == cfg.get("environment") and cfg.get("project") == fs.project_id), None)
            except ValueError:
                env = None
        else:
            env = None
        env = env or next((e for e in envs if e["name"] == project["slug"]), None) or await fs.create_environment(project["slug"])
        self.db.set_flagsmith_env(project["slug"], env["id"], env["api_key"])
        return self.db.flagsmith_env(project["slug"])

    # ------------------------------------------------------------ tools

    async def setup_experiment(self, chat_id: str, args: dict) -> dict:
        chat, project = self._chat(chat_id)
        fs = self._need()
        short = re.sub(r"[^a-z0-9_]", "_", str(args.get("flag") or "").lower()).strip("_")
        variant = re.sub(r"[^a-z0-9_]", "_", str(args.get("variant") or "new").lower()).strip("_") or "new"
        event = re.sub(r"[^a-zA-Z0-9_.-]", "_", str(args.get("event") or "")).strip("_")
        if not FLAG_NAME.match(short) or not event or variant == "control":
            raise ValueError("give a short flag name (letters, numbers, _), a variant key other than 'control', and the success event name")
        existing = self.db.experiment(chat_id)
        if existing and existing["status"] in ("running", "shipped"):
            raise ValueError("this chat's test has already started; start a new chat for another test")
        env = await self.environment(project, chat)
        flag = f"{re.sub(r'[^a-z0-9]', '_', project['slug'])}__{short}"[:60]  # flags are shared across environments
        feature = await fs.feature(flag) or await fs.create_feature(flag, f"Laughing Engine: {chat.get('title') or short}")
        option = next((o for o in feature.get("multivariate_options", []) if o.get("key") == variant), None) or await fs.add_variation(feature["id"], variant)
        metric = await fs.metric_for(env["environment_key"], event)
        self.db.save_experiment(chat_id, flag=flag, feature_id=feature["id"], variant_key=variant, variation_id=option["id"],
                                event=event, metric_id=metric, status="ready")
        return {
            "kind": "experiment", "state": "ready", "flag": flag, "variant": variant, "event": event,
            "environment_key": env["environment_key"],
            "how_to_wire_it": (
                f"Use @flagsmith/flagsmith (JS/React) with environmentID '{env['environment_key']}' (a public client key; "
                "fine to put in the code), a stable visitor identity, and enableEvents: true. Read the flag with "
                f"getExperimentFlag('{flag}'): when its .variant is '{variant}', show the new version; otherwise the current one. "
                f"Call trackEvent('{event}') when a visitor succeeds. For previews, also show the new version when the URL "
                f"has ?variant={variant}, then call show_preview with query '?variant={variant}'."
            ),
        }

    async def start_experiment(self, chat_id: str, args: dict) -> dict:
        chat, project = self._chat(chat_id)
        fs = self._need()
        exp = self.db.experiment(chat_id)
        if not exp:
            raise ValueError("call setup_experiment first")
        if exp["status"] == "running":
            return {"kind": "experiment", "state": "running", "flag": exp["flag"], "variant": exp["variant_key"], "event": exp["event"]}
        env = await self.environment(project, chat)
        hypothesis = str(args.get("hypothesis") or f"The new version gets more {exp['event']}.")[:500]
        made = await fs.create_experiment(env["environment_key"], exp["feature_id"], exp["variation_id"], exp["metric_id"],
                                          chat.get("title") or exp["flag"], hypothesis)
        await fs.start(env["environment_key"], made["id"])
        self.db.save_experiment(chat_id, experiment_id=made["id"], status="running")
        return {"kind": "experiment", "state": "running", "flag": exp["flag"], "variant": exp["variant_key"], "event": exp["event"],
                "hypothesis": hypothesis, "split": 50}

    async def simulate_visitors(self, chat_id: str, args: dict) -> dict:
        chat, project = self._chat(chat_id)
        exp = self.db.experiment(chat_id)
        if not exp or exp["status"] != "running":
            raise ValueError("start the experiment first")
        env = await self.environment(project, chat)
        visitors = max(50, min(int(args.get("visitors") or 400), 2000))
        rates = {"control": float(args.get("current_rate") or 0.10), exp["variant_key"]: float(args.get("new_rate") or 0.13)}
        seen = await asyncio.to_thread(simulate, env["environment_key"], exp["flag"], exp["event"], visitors, rates)
        self.simulated[chat_id] = time.monotonic()
        return {"kind": "visitors", "sent": visitors, "simulated": True,
                "now": seen.get("control", {"visitors": 0, "conversions": 0}),
                "new": seen.get(exp["variant_key"], {"visitors": 0, "conversions": 0})}

    async def latest(self, chat_id: str, wait_to_settle: bool) -> dict | None:
        """The test's numbers, recalculated by Flagsmith when allowed.

        Flagsmith allows one recalculation every 5 minutes and records when it was asked; its
        record (not ours) decides, so restarts don't matter. With wait_to_settle False (the
        background watcher) it returns None instead of waiting for fresh visitors' events.
        """
        chat, project = self._chat(chat_id)
        fs = self._need()
        exp = self.db.experiment(chat_id)
        if not exp or not exp.get("experiment_id"):
            raise ValueError("there's no running test in this chat yet")
        env = await self.environment(project, chat)
        key, eid = env["environment_key"], exp["experiment_id"]
        raw = await fs.results(key, eid, refresh=False)
        asked = _when((raw.get("results") or {}).get("refresh_requested_at"))
        since = (datetime.now(timezone.utc) - asked).total_seconds() if asked else None
        can_refresh = exp["status"] == "running" and (since is None or since >= REFRESH_EVERY + 2)
        if can_refresh:
            # don't spend it before the latest visitors' events have reached Flagsmith
            wait = SETTLE - (time.monotonic() - self.simulated.get(chat_id, -SETTLE))
            if wait > 0:
                if not wait_to_settle:
                    return None
                await asyncio.sleep(wait)
            before = (raw.get("results") or {}).get("as_of")
            if await fs.refresh(key, eid):
                for _ in range(15):  # the recalculation lands a few seconds later
                    await asyncio.sleep(2)
                    raw = await fs.results(key, eid, refresh=False)
                    if (raw.get("results") or {}).get("as_of") != before:
                        break
            since = 0
        numbers = summarize(raw, exp["variant_key"])
        next_minutes = max(1, math.ceil((REFRESH_EVERY - (since or 0)) / 60))
        self.db.save_experiment(chat_id, results={**numbers, "next_update_minutes": next_minutes})
        # "test" (not "status"): a card's own status is its tool call's state
        return {"kind": "results", "flag": exp["flag"], "event": exp["event"], "test": exp["status"],
                "updated_now": can_refresh, "next_update_minutes": next_minutes, **numbers}

    async def show_results(self, chat_id: str, args: dict) -> dict:
        return await self.latest(chat_id, wait_to_settle=True)

    async def ship_winner(self, chat_id: str, args: dict) -> dict:
        chat, project = self._chat(chat_id)
        fs = self._need()
        exp = self.db.experiment(chat_id)
        if not exp or exp["status"] != "running":
            raise ValueError("there's no running test to finish")
        winner = "new" if str(args.get("winner") or "new").lower() in ("new", exp["variant_key"]) else "current"
        env = await self.environment(project, chat)
        await fs.complete(env["environment_key"], exp["experiment_id"], exp["variation_id"] if winner == "new" else None)
        self.db.save_experiment(chat_id, status="shipped")
        return {"kind": "shipped", "winner": winner, "flag": exp["flag"],
                "next": "The winner now goes to everyone. Remove the losing version from the code and publish again."}

    def experiment_card(self, chat_id: str) -> dict | None:
        """What the dashboard and rail need about this chat's test."""
        exp = self.db.experiment(chat_id)
        if not exp:
            return None
        return {"flag": exp["flag"], "variant": exp["variant_key"], "event": exp["event"], "status": exp["status"],
                "results": exp["results"], "updated_at": exp["updated_at"]}

    def mcp_tools(self) -> list[mcp_server.Tool]:
        T = mcp_server.Tool
        return [
            T("setup_experiment",
              "Prepare an A/B test in Flagsmith for this change: a flag with the current version and a new one, and the success "
              "event to count. Call it before building the new version; it returns exactly how to wire the code.",
              {"type": "object", "properties": {
                  "flag": {"type": "string", "description": "Short snake_case name for what's tested, e.g. \"short_form\"."},
                  "variant": {"type": "string", "description": "Key for the new version, e.g. \"short\"."},
                  "event": {"type": "string", "description": "The event a visitor sends on success, e.g. \"signup_completed\"."},
              }, "required": ["flag", "variant", "event"]},
              self.setup_experiment),
            T("start_experiment",
              "Start the test: half of visitors get the new version, and Flagsmith starts counting. Only after the person approves.",
              {"type": "object", "properties": {"hypothesis": {"type": "string", "description": "One plain sentence: what should improve and why."}}},
              self.start_experiment),
            T("simulate_visitors",
              "Send simulated visitors through the running test (this demo has no real traffic). Use when the person asks to see it in action.",
              {"type": "object", "properties": {
                  "visitors": {"type": "integer", "description": "How many, 50-2000. Default 400."},
                  "current_rate": {"type": "number", "description": "Share of current-version visitors who succeed. Default 0.10."},
                  "new_rate": {"type": "number", "description": "Share of new-version visitors who succeed. Default 0.13."},
              }},
              self.simulate_visitors),
            T("show_results",
              "Get the test's latest numbers from Flagsmith. The app shows them; you sum them up in a sentence.",
              {"type": "object", "properties": {}},
              self.show_results),
            T("ship_winner",
              "Finish the test and send the winning version to every visitor. Only when the person clearly says to.",
              {"type": "object", "properties": {"winner": {"type": "string", "enum": ["new", "current"]}}, "required": ["winner"]},
              self.ship_winner),
        ]
