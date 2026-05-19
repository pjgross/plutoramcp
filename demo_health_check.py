#!/usr/bin/env python3
"""
Demo health check scheduler for Plutora environments.

Sets health check status for demo environments each time it runs:
  - 08:00–18:00 local time: 95% chance online, 5% chance offline (per environment, independently)
  - Outside 08:00–18:00:   always offline

Intended to be run hourly via cron:
  0 * * * * /Users/peter.gross/code/code/python/mcp/.venv/bin/python \
            /Users/peter.gross/code/code/python/mcp/demo_health_check.py \
            >> /Users/peter.gross/code/code/python/mcp/demo_health_check.log 2>&1
"""

import random
import sys
import os
from datetime import datetime

_BASE = os.path.dirname(os.path.abspath(__file__))
if _BASE not in sys.path:
    sys.path.insert(0, _BASE)

from plutora_client import api_post_form

ENVIRONMENTS = {
    "ERP_SIT":    "add2cc6e-8735-f111-abc0-06b344cd22ba",
    "ERP_UAT":    "ead2cc6e-8735-f111-abc0-06b344cd22ba",
    "CRM_SIT":    "70d2cc6e-8735-f111-abc0-06b344cd22ba",
    "CRM_UAT":    "81d2cc6e-8735-f111-abc0-06b344cd22ba",
    "Portal_SIT": "05d3cc6e-8735-f111-abc0-06b344cd22ba",
    "Portal_UAT": "41d3cc6e-8735-f111-abc0-06b344cd22ba",
}

BUSINESS_HOURS_START = 8   # inclusive
BUSINESS_HOURS_END   = 18  # exclusive
ONLINE_PROBABILITY   = 0.95


def determine_health(hour: int) -> int:
    """Return 1 (online/healthy) or 2 (offline/unhealthy)."""
    if BUSINESS_HOURS_START <= hour < BUSINESS_HOURS_END:
        return 1 if random.random() < ONLINE_PROBABILITY else 2
    return 2


def main() -> None:
    now = datetime.now()
    timestamp = now.strftime("%Y-%m-%d %H:%M:%S")
    in_hours = BUSINESS_HOURS_START <= now.hour < BUSINESS_HOURS_END

    print(f"[{timestamp}] Demo health check — {'business hours' if in_hours else 'out of hours'}")

    errors = 0
    for name, env_id in ENVIRONMENTS.items():
        health = determine_health(now.hour)
        label = "online" if health == 1 else "offline"
        try:
            api_post_form("/environmentHealthCheck", {
                "environmentId": env_id,
                "health": health,
                "testName": "Demo Health Check",
            })
            print(f"  {name}: {label}")
        except Exception as e:
            print(f"  {name}: ERROR — {e}", file=sys.stderr)
            errors += 1

    if errors:
        sys.exit(1)


if __name__ == "__main__":
    main()
