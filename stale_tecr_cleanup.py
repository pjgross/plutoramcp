#!/usr/bin/env python3
"""
Stale TECR cleanup script.

Finds TECRs whose end date (dueDate) is more than 2 weeks in the past and
transitions them to the configured type and/or status.

Configuration in credentials.cfg under "stale_tecr_cleanup":
  type_filter   (optional) — only process TECRs matching this type name
  target_type   (optional) — change TECR type to this name
  target_status (required) — change TECR status to this name

Usage:
    python stale_tecr_cleanup.py              # live run
    python stale_tecr_cleanup.py --dry-run    # log only, no API writes
"""

import argparse
import sys
import os
from datetime import datetime, timedelta, timezone

_BASE = os.path.dirname(os.path.abspath(__file__))
if _BASE not in sys.path:
    sys.path.insert(0, _BASE)

from plutora_client import api_get, api_get_all, api_put, cfg_section


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _find_lookup(items: list[dict], name: str) -> str | None:
    """Case-insensitive exact match on lookup value name → UUID."""
    target = name.strip().lower()
    for item in items:
        if item.get("value", "").strip().lower() == target:
            return item["id"]
    return None


def _load_lookup(lookup_type: str) -> list[dict]:
    raw = api_get(f"/lookupfields/{lookup_type}")
    return raw if isinstance(raw, list) else raw.get("resultSet", [])


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="Stale TECR cleanup")
    parser.add_argument("--dry-run", action="store_true",
                        help="Log what would be done without making any API writes")
    args = parser.parse_args()
    dry_run = args.dry_run

    now = datetime.now(tz=timezone.utc)
    cutoff = now - timedelta(weeks=2)
    cutoff_str = cutoff.strftime("%Y-%m-%d")
    timestamp = now.strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{timestamp}] Stale TECR cleanup {'(DRY RUN) ' if dry_run else ''}starting")
    print(f"  Cutoff date: {cutoff_str} (2 weeks ago)")

    # --- Read config ---
    cfg = cfg_section("stale_tecr_cleanup")
    type_filter_name = cfg.get("type_filter", "").strip()
    target_type_name = cfg.get("target_type", "").strip()
    target_status_name = cfg.get("target_status", "").strip()

    if not target_status_name:
        print(
            "ERROR: 'stale_tecr_cleanup.target_status' is not set in credentials.cfg",
            file=sys.stderr,
        )
        sys.exit(1)

    # --- Resolve target names to UUIDs (needed for the PUT body) ---
    print("\nLoading lookups...")
    cr_types = _load_lookup("ChangeRequestType")
    cr_statuses = _load_lookup("ChangeRequestStatus")

    # Validate type_filter name (used as-is in the filter string, but verify it exists)
    if type_filter_name:
        if _find_lookup(cr_types, type_filter_name) is None:
            available = [t.get("value") for t in cr_types if t.get("value")]
            print(
                f"ERROR: type_filter '{type_filter_name}' not found in ChangeRequestType.\n"
                f"  Available: {available}",
                file=sys.stderr,
            )
            sys.exit(1)
        print(f"  Type filter : {type_filter_name}")

    target_type_id = None
    if target_type_name:
        target_type_id = _find_lookup(cr_types, target_type_name)
        if target_type_id is None:
            available = [t.get("value") for t in cr_types if t.get("value")]
            print(
                f"ERROR: target_type '{target_type_name}' not found in ChangeRequestType.\n"
                f"  Available: {available}",
                file=sys.stderr,
            )
            sys.exit(1)
        print(f"  Target type  : {target_type_name}")

    target_status_id = _find_lookup(cr_statuses, target_status_name)
    if target_status_id is None:
        available = [s.get("value") for s in cr_statuses if s.get("value")]
        print(
            f"ERROR: target_status '{target_status_name}' not found in ChangeRequestStatus.\n"
            f"  Available: {available}",
            file=sys.stderr,
        )
        sys.exit(1)
    print(f"  Target status: {target_status_name}")

    # --- Build server-side filter and fetch matching TECRs ---
    filter_parts = [
        f"`dueDate` <= `{cutoff_str}`",
        f"`CRStatus` NotEquals `{target_status_name}`",
    ]
    if type_filter_name:
        filter_parts.append(f"`crType` = `{type_filter_name}`")
    tecr_filter = " and ".join(filter_parts)

    print(f"\nFetching TECRs with filter: {tecr_filter}")
    stale = api_get_all("/TECRs", params={"filter": tecr_filter})
    print(f"  Stale (>2 weeks past due): {len(stale)}")

    if not stale:
        print("\nNothing to update.")
        return

    change_summary = f"status → {target_status_name}"
    if target_type_id:
        change_summary += f", type → {target_type_name}"

    # --- Process stale TECRs ---
    print()
    errors = 0
    updated = 0

    for tecr in stale:
        tecr_id = tecr["id"]
        title = tecr.get("title", tecr_id)
        due_str = (tecr.get("dueDate") or "")[:10]
        print(f"  {title}  (due: {due_str})  [{change_summary}]")

        if dry_run:
            continue

        try:
            existing = api_get(f"/TECRs/{tecr_id}")
        except Exception as e:
            print(f"    ERROR fetching full record: {e}", file=sys.stderr)
            errors += 1
            continue

        updates = {"crStatusID": target_status_id}
        if target_type_id:
            updates["crTypeID"] = target_type_id

        try:
            api_put(f"/TECRs/{tecr_id}", {**existing, **updates})
            updated += 1
            print(f"    → Updated")
        except Exception as e:
            print(f"    ERROR updating: {e}", file=sys.stderr)
            errors += 1

    # --- Summary ---
    done_ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if dry_run:
        print(f"\n[{done_ts}] DRY RUN complete — {len(stale)} TECR(s) would be updated")
    else:
        print(f"\n[{done_ts}] Done — {updated}/{len(stale)} updated, {errors} error(s)")
    if errors:
        sys.exit(1)


if __name__ == "__main__":
    main()
