# Flagsmith

How the app uses Flagsmith, and the API details that matter.

## Layout

The team's Flagsmith organisation `qwerty` (42406) is on the **free plan: one project, one seat**. So:

- **One Flagsmith project** for the whole app: `signup-demo` (56986), set as `FLAGSMITH_PROJECT_ID`.
- **One environment per app project**, created by the app the first time a project runs a test. If the repo has a `flagsmith.json` (the Flagsmith CLI's binding file) pointing at an environment of our project, that one is used — `signup-demo` uses `Production` (client key `9vYGwPin8QkJ4osy8JrMbm`). Each environment comes with Flagsmith's managed warehouse.
- **Flags are shared by all environments**, so the app prefixes them with the app project: `signup_demo__short_form`.
- **The team key** (`laughing-engine-team`, admin) is `FLAGSMITH_API_KEY` in the git-ignored `.env`. Revoke it in Organisation settings → API keys.

## The agent's tools

| Tool | Does | Card |
|---|---|---|
| `setup_experiment(flag, variant, event)` | environment (if needed), flag with `control` + the new version's key, metric for the success event | Test ready — and returns how to wire the code |
| `start_experiment(hypothesis)` | experiment, 50/50, started (locks the flag) | Test running |
| `simulate_visitors(visitors, current_rate, new_rate)` | simulated identities through the Python SDK: exposure, then the event at each version's rate | Visitors |
| `show_results()` | latest numbers (recalculated when allowed) | Results |
| `ship_winner(winner)` | `complete/` with the winner (or control) | Winner picked |

The wiring the tool asks for: `@flagsmith/flagsmith`, `environmentID` = the environment's client key, a stable visitor identity, `enableEvents: true`, `getExperimentFlag(flag).variant` to choose the version, `trackEvent(event)` on success, and `?variant=<key>` to force the new version for preview screenshots.

## Results, without anyone polling

Flagsmith has **no webhook or stream for results**, and recalculates them **at most once every 5 minutes** (it returns `429 … available in N seconds` otherwise). So:

- **The server's watcher** (`apps/api/watcher.py`) looks every 15 s at each running test, recalculates at the first allowed moment — judged from Flagsmith's own `refresh_requested_at`, so restarts don't matter — and saves the numbers.
- It waits **45 s after simulated visitors** before spending a recalculation: events need time to land, and one used too early comes back empty.
- When numbers change it **pushes `le.results` down the chat's event stream**; the newest results card and the status rail update themselves. The same watcher pushes `le.live` when a published branch's preview link is ready.
- The agent's `show_results` reads the same saved numbers.

Shape we read: `results.payload.metrics[0].variants.<key>.{n,sum}`, `.inference.<key>.{lift, ci_low, ci_high, chance_to_win}`, `srm_p_value` (below 0.01 = lopsided split, don't trust), hourly `conversions_timeseries` / `exposures_timeseries`, `as_of`, `refresh_requested_at`. "Collecting" until each version has ≥ 50 visitors and ≥ 5 conversions.

Measured run (`signup-demo`, "Signup form A/B test"): 800 simulated visitors → current 34/376 (9.0%), short form 64/424 (15.1%) → 98% chance the new version is better, +67% (likely +1% to +132%).

## Calls that work

```text
environment POST /environments/                       {"name","project"}
flag        POST /projects/P/features/                {"name","type":"MULTIVARIATE","initial_value":"control","default_enabled":true}
variation   POST /projects/P/features/F/mv-options/   {"feature":F,"type":"unicode","string_value":KEY,"key":KEY,"default_percentage_allocation":0}
metric      POST /environments/ENV/experiment-metrics/ {"name","aggregation":"occurrence","direction":"up","definition":{"version":1,"event":EVENT}}
experiment  POST /environments/ENV/experiments/       {"feature":F,"name","hypothesis","metrics":[{"metric":M,"expected_direction":"increase"}],
                                                        "experiment_rollout":{"enabled":true,"rollout_percentage":100,
                                                          "feature_state_value":{"type":"string","value":"control"},
                                                          "multivariate_feature_state_values":[{"multivariate_feature_option":V,"percentage_allocation":50}]}}
start       POST /environments/ENV/experiments/X/start/
refresh     POST /environments/ENV/experiments/X/results/refresh/    (once per 5 min)
results     GET  /environments/ENV/experiments/X/results/
end         POST /environments/ENV/experiments/X/complete/  {"rollout_decision":"variant","rollout_variant":V} | {"rollout_decision":"control"}
```

All under `https://api.flagsmith.com/api/v1`, header `Authorization: Api-Key <FLAGSMITH_API_KEY>`.

## Where Flagsmith's docs are wrong or thin

- **Projects:** the free plan allows one; creating a second returns 403 through the API (the CLI says why).
- **Experiment body:** `feature_state_value` must be `{"type":"string","value":...}`; the guide's `"unicode"`/`string_value` shape returns 400.
- **Variations:** the body needs `"feature"` too, and every variation needs a `key`, or exposures aren't recorded.
- **JS package:** experiments need **`@flagsmith/flagsmith`** (12.6.0); the older `flagsmith` package has no `getExperimentFlag` / `trackEvent`.
- **Ending by API** isn't documented; `complete/` above works.

## SDK notes

- An exposure is recorded only while the experiment is **running**; before that the SDK skips silently.
- Events accept the client key, so simulated visitors need no secret.
- Never serve one identity two versions (it gets quarantined).
- The Python SDK buffers events; `close()` flushes them.
