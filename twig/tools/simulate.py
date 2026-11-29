# /// script
# requires-python = ">=3.10"
# dependencies = ["flagsmith>=6.7.0"]
# ///
"""Send simulated visitors through a running Flagsmith experiment.

Each fake visitor gets its own identifier, is served the flag with
get_experiment_flag (which records the exposure), and converts with the
probability given for the variant it saw.

    set FLAGSMITH_ENVIRONMENT_KEY=<env key>    (the client-side key works; events accept it)
    uv run tools/simulate.py --flag signup_form --users 400 --rate control=0.10 --rate short=0.16

Simulated traffic is allowed by the hackathon rules ("simulated traffic is fine").
"""

import argparse
import os
import random
import sys
import time
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from flagsmith import Flagsmith


def parse_rates(pairs: list[str]) -> dict[str, float]:
    rates = {}
    for pair in pairs:
        key, _, value = pair.partition("=")
        if not value:
            sys.exit(f"--rate expects key=probability, got {pair!r}")
        rates[key] = float(value)
    return rates


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--flag", required=True, help="experiment flag name")
    p.add_argument("--event", default="signup_completed", help="conversion event name")
    p.add_argument("--users", type=int, default=400)
    p.add_argument("--rate", action="append", default=[], help="variant_key=probability; repeatable")
    p.add_argument("--default-rate", type=float, default=0.10, help="rate for variants not listed")
    p.add_argument("--prefix", default=None, help="identifier prefix (default: random per run)")
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("--api-url", default=os.environ.get("FLAGSMITH_API_URL"))
    args = p.parse_args()

    key = os.environ.get("FLAGSMITH_ENVIRONMENT_KEY")
    if not key:
        sys.exit("set FLAGSMITH_ENVIRONMENT_KEY (server-side key) first")

    rates = parse_rates(args.rate)
    rng = random.Random(args.seed)
    # A fresh prefix per run keeps every identity new, so nobody is served two variations.
    prefix = args.prefix or f"sim-{uuid.uuid4().hex[:6]}"

    kwargs = {"environment_key": key, "enable_events": True}
    if args.api_url:
        kwargs["api_url"] = args.api_url
    flagsmith = Flagsmith(**kwargs)

    exposed: Counter[str] = Counter()
    converted: Counter[str] = Counter()
    not_enrolled = 0

    def visit(i: int) -> tuple[str | None, bool]:
        identifier = f"{prefix}-{i:05d}"
        flag = flagsmith.get_experiment_flag(args.flag, identifier)
        variant = getattr(flag, "variant", None)
        if variant is None:
            return None, False
        did_convert = rng.random() < rates.get(variant, args.default_rate)
        if did_convert:
            flagsmith.track_event(args.event, identifier=identifier)
        return variant, did_convert

    started = time.time()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for variant, did_convert in pool.map(visit, range(args.users)):
            if variant is None:
                not_enrolled += 1
                continue
            exposed[variant] += 1
            if did_convert:
                converted[variant] += 1

    flagsmith.close()  # flushes buffered exposure and conversion events

    print(f"prefix {prefix} - {args.users} visitors - {time.time() - started:.1f}s")
    for variant in sorted(exposed):
        n, c = exposed[variant], converted[variant]
        print(f"  {variant:<16} exposed {n:>5}   {args.event} {c:>4}   ({c / n:.1%})")
    if not_enrolled:
        print(f"  not enrolled     {not_enrolled:>5}   (flag off, missing, or experiment not running)")


if __name__ == "__main__":
    main()
