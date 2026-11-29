"""Flagsmith Admin API, as used by the agent's experiment tools.

The team's Flagsmith account holds one Flagsmith project (the free plan allows one). Each app
project gets its own *environment* in it: its own client key, flag values and experiments.
Flags are shared across environments, so flag names carry the app project's name.
Calls and body shapes are the ones proven by hand (docs/flagsmith.md).
"""

import random
import uuid
from concurrent.futures import ThreadPoolExecutor

import httpx

API = "https://api.flagsmith.com/api/v1"


class FlagsmithError(Exception):
    pass


class Flagsmith:
    def __init__(self, api_key: str, project_id: int, http: httpx.AsyncClient | None = None):
        self.project_id = project_id
        self.http = http or httpx.AsyncClient(base_url=API, timeout=30, headers={"authorization": f"Api-Key {api_key}"})

    async def _call(self, method: str, path: str, **kw) -> dict | list | None:
        resp = await self.http.request(method, path, **kw)
        if resp.status_code >= 400:
            raise FlagsmithError(f"Flagsmith {method} {path} → {resp.status_code}: {resp.text[:300]}")
        return resp.json() if resp.content else None

    # environments (one per app project)
    async def environments(self) -> list[dict]:
        return (await self._call("GET", "/environments/", params={"project": self.project_id}))["results"]

    async def create_environment(self, name: str) -> dict:
        return await self._call("POST", "/environments/", json={"name": name, "project": self.project_id})

    # flags (project-wide) and their versions
    async def feature(self, name: str) -> dict | None:
        found = await self._call("GET", f"/projects/{self.project_id}/features/", params={"search": name, "page_size": 50})
        return next((f for f in found["results"] if f["name"] == name), None)

    async def create_feature(self, name: str, description: str) -> dict:
        return await self._call("POST", f"/projects/{self.project_id}/features/", json={
            "name": name, "type": "MULTIVARIATE", "initial_value": "control", "default_enabled": True, "description": description,
        })

    async def add_variation(self, feature_id: int, key: str) -> dict:
        # every variation needs a key, or Flagsmith records no exposures for it
        return await self._call("POST", f"/projects/{self.project_id}/features/{feature_id}/mv-options/", json={
            "feature": feature_id, "type": "unicode", "string_value": key, "default_percentage_allocation": 0, "key": key,
        })

    # metrics and experiments (per environment)
    async def metric_for(self, env_key: str, event: str) -> int:
        found = await self._call("GET", f"/environments/{env_key}/experiment-metrics/")
        for m in found["results"]:
            if (m.get("definition") or {}).get("event") == event and m.get("aggregation") == "occurrence":
                return m["id"]
        made = await self._call("POST", f"/environments/{env_key}/experiment-metrics/", json={
            "name": event.replace("_", " ").capitalize(), "description": f"Visitors who triggered {event}",
            "aggregation": "occurrence", "direction": "up", "definition": {"version": 1, "event": event},
        })
        return made["id"]

    async def create_experiment(self, env_key: str, feature_id: int, variation_id: int, metric_id: int, name: str, hypothesis: str, split: int = 50) -> dict:
        return await self._call("POST", f"/environments/{env_key}/experiments/", json={
            "feature": feature_id, "name": name[:250], "hypothesis": hypothesis,
            "metrics": [{"metric": metric_id, "expected_direction": "increase"}],
            "experiment_rollout": {
                "enabled": True, "rollout_percentage": 100,
                "feature_state_value": {"type": "string", "value": "control"},  # not "unicode": that body is refused
                "multivariate_feature_state_values": [{"multivariate_feature_option": variation_id, "percentage_allocation": split}],
            },
        })

    async def start(self, env_key: str, experiment_id: int) -> dict:
        return await self._call("POST", f"/environments/{env_key}/experiments/{experiment_id}/start/")

    async def results(self, env_key: str, experiment_id: int, refresh: bool) -> dict:
        if refresh:
            try:  # allowed once every 5 minutes; otherwise the last results stand
                await self._call("POST", f"/environments/{env_key}/experiments/{experiment_id}/results/refresh/")
            except FlagsmithError:
                pass
        return await self._call("GET", f"/environments/{env_key}/experiments/{experiment_id}/results/")

    async def refresh(self, env_key: str, experiment_id: int) -> bool:
        """Ask Flagsmith to recalculate the results (allowed once every 5 minutes)."""
        resp = await self.http.post(f"/environments/{env_key}/experiments/{experiment_id}/results/refresh/")
        return resp.status_code < 400

    async def complete(self, env_key: str, experiment_id: int, variation_id: int | None) -> dict:
        body = {"rollout_decision": "variant", "rollout_variant": variation_id} if variation_id else {"rollout_decision": "control"}
        return await self._call("POST", f"/environments/{env_key}/experiments/{experiment_id}/complete/", json=body)


def simulate(env_key: str, flag: str, event: str, visitors: int, rates: dict[str, float]) -> dict:
    """Send simulated visitors through a running experiment (the hackathon allows simulated traffic).
    Each visitor is a new identity, is served the flag (an exposure) and converts at its version's rate."""
    from flagsmith import Flagsmith as SDK  # the SDK is only needed here

    sdk = SDK(environment_key=env_key, enable_events=True)
    prefix = f"sim-{uuid.uuid4().hex[:6]}"
    rng = random.Random()

    def visit(i: int) -> tuple[str | None, bool]:
        ident = f"{prefix}-{i:05d}"
        version = getattr(sdk.get_experiment_flag(flag, ident), "variant", None)
        if version is None:
            return None, False
        converted = rng.random() < rates.get(version, rates.get("control", 0.1))
        if converted:
            sdk.track_event(event, identifier=ident)
        return version, converted

    seen: dict[str, list[int]] = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        for version, converted in pool.map(visit, range(visitors)):
            if version is not None:
                seen.setdefault(version, [0, 0])
                seen[version][0] += 1
                seen[version][1] += int(converted)
    sdk.close()  # flushes the buffered events
    return {v: {"visitors": n, "conversions": c} for v, (n, c) in seen.items()}
