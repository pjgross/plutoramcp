#!/usr/bin/env python3
"""
Demo lifecycle simulator for Plutora environments.

Runs daily at 06:00 to advance demo data state:

  1. CLOSE PAST RELEASES
     - Any release whose implementationDate has passed is moved to "Completed"
     - All changes linked to that release are moved to "Done"

  2. ACTIVATE PAST SIT BOOKINGS
     - For every booking whose startDate has passed, where the phase is SIT:
       * Create a build (SUCCESSFUL) for each subsystem, with full CI/CD job steps
       * Raise a SIT TECR linking the build, SIT environment, and release

  3. ACTIVATE PAST UAT BOOKINGS
     - For every past UAT booking: raise a UAT TECR reusing the SIT build

All operations are idempotent — safe to re-run.  Checks for existing TECRs by
title and existing builds by buildTag before creating.

Usage:
    python demo_lifecycle_simulator.py              # live run
    python demo_lifecycle_simulator.py --dry-run    # log only, no API writes

Intended cron schedule:
    0 6 * * * /Users/peter.gross/code/code/python/mcp/.venv/bin/python \\
              /Users/peter.gross/code/code/python/mcp/demo_lifecycle_simulator.py \\
              >> /Users/peter.gross/code/code/python/mcp/demo_lifecycle_simulator.log 2>&1
"""

import argparse
import sys
import os
from datetime import datetime, timedelta, timezone

_BASE = os.path.dirname(os.path.abspath(__file__))
if _BASE not in sys.path:
    sys.path.insert(0, _BASE)

from cli import _build_registry
from plutora_client import api_get

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

SUBSYSTEM_MAP = {
    "CRM":    ["CRM_Client",    "CRM_Server",    "CRM_Database"],
    "ERP":    ["ERP_Client",    "ERP_Server",    "ERP_Database"],
    "Portal": ["Portal_Client", "Portal_Server", "Portal_Database"],
}

SUBSYSTEM_JOBS = {
    "Client": [
        "Source Checkout", "Dependency Install", "Lint", "Compile",
        "Unit Tests", "End-to-End Tests", "Bundle", "Publish Artifact",
    ],
    "Server": [
        "Source Checkout", "Dependency Install", "Compile", "Unit Tests",
        "Integration Tests", "Code Coverage", "Package", "Publish Artifact",
    ],
    "Database": [
        "Source Checkout", "Schema Validation", "Migration Dry Run", "Unit Tests",
        "Integration Tests", "Performance Tests", "Package Scripts", "Publish Artifact",
    ],
}

# Hour of day (local) at which CI pipeline starts per subsystem type
BUILD_START_HOURS = {"Client": 6, "Server": 7, "Database": 8}

# Each job step runs for ~10 minutes
JOB_DURATION_MINUTES = 10

SIMULATED_COMMITS = [
    "a1b2c3d", "e4f5a6b", "7c8d9e0", "f1a2b3c", "4d5e6f7",
    "8a9b0c1", "d2e3f4a", "5b6c7d8", "e9f0a1b", "2c3d4e5",
]

NIL_UUID = "00000000-0000-0000-0000-000000000000"

# Only manage releases whose identifier starts with one of these prefixes.
# This prevents the simulator touching legacy test/sample data in the instance.
DEMO_PREFIXES = ("CRM_2026_", "ERP_2026_", "Portal_2026_")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _parse_date(date_str: str):
    """Return the LOCAL date from an ISO 8601 UTC string, or None.

    Plutora stores datetimes in UTC. Dates like '2026-03-31T23:00:00' are
    midnight BST (UTC+1), so the local date is 2026-04-01.
    """
    if not date_str:
        return None
    try:
        dt = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone().date()
    except ValueError:
        return None


def _local_date_str(date_str: str) -> str:
    """Return a YYYY-MM-DD string in local time from a UTC ISO 8601 string."""
    d = _parse_date(date_str)
    return d.strftime("%Y-%m-%d") if d else date_str[:10]


def _find_lookup(items: list[dict], *substrings: str) -> str | None:
    """Return the id of the first lookup item whose value matches all substrings (case-insensitive)."""
    for item in items:
        val = item.get("value", "").lower()
        if all(s.lower() in val for s in substrings):
            return item["id"]
    return None


def _complete_criteria(
    tools: dict,
    release_id: str,
    title_filters: list[str] | None,
    dry_run: bool,
    completed_date: str = None,
    log_prefix: str = "    ",
) -> None:
    """Complete criteria on a release.

    title_filters:  list of substrings matched case-insensitively against
                    criterion titles.  Pass None to complete ALL non-completed
                    criteria.
    completed_date: ISO 8601 string for actualCompletedDate (mandatory by the
                    API when setting status=Completed). Defaults to today.
    """
    if completed_date is None:
        completed_date = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")

    try:
        crits = tools["search_release_criteria"](release_id=release_id)
    except Exception as e:
        print(f"{log_prefix}WARNING: could not fetch criteria: {e}", file=sys.stderr)
        return

    if title_filters is None:
        # Complete every criterion that isn't already done
        for crit in crits:
            if crit.get("status") == "Completed":
                continue
            print(f"{log_prefix}→ Completing criterion: {crit.get('title', crit['id'])}")
            if not dry_run:
                try:
                    tools["update_release_criterion"](
                        release_id=release_id,
                        criterion_id=crit["id"],
                        status="Completed",
                        actual_completed_date=completed_date,
                    )
                except Exception as e:
                    print(f"{log_prefix}  ERROR: {e}", file=sys.stderr)
    else:
        for substr in title_filters:
            matches = [c for c in crits if substr.lower() in c.get("title", "").lower()]
            if not matches:
                print(f"{log_prefix}WARNING: no criterion matching '{substr}'")
                continue
            for crit in matches:
                if crit.get("status") == "Completed":
                    print(f"{log_prefix}SKIP (already Completed): {crit.get('title')}")
                    continue
                print(f"{log_prefix}→ Completing criterion: {crit.get('title')}")
                if not dry_run:
                    try:
                        tools["update_release_criterion"](
                            release_id=release_id,
                            criterion_id=crit["id"],
                            status="Completed",
                            actual_completed_date=completed_date,
                        )
                    except Exception as e:
                        print(f"{log_prefix}  ERROR: {e}", file=sys.stderr)


def _find_build(tools: dict, system_id: str, release_identifier: str) -> str | None:
    """Return the id of an existing build for this system+tag, or None.

    The /builds?systemId= server-side filter is unreliable, so we filter
    the results client-side by systemId.
    """
    builds = tools["search_builds"](
        filter=f"`buildTag` = `{release_identifier}`",
    )
    # Filter client-side: match exact systemId
    matching = [b for b in builds if b.get("systemId") == system_id]
    return matching[0]["id"] if matching else None


def _create_build_with_jobs(
    tools: dict,
    subsystem_id: str,
    subsystem_name: str,
    build_number: int,
    release_id: str,
    release_identifier: str,
    booking_start_str: str,
) -> str | None:
    """Create a build and add simulated CI/CD job execution steps. Returns build id."""
    commit = SIMULATED_COMMITS[build_number % len(SIMULATED_COMMITS)]

    try:
        build = tools["create_build"](
            system=subsystem_id,
            build_number=str(build_number),
            build_status="SUCCESSFUL",
            release=release_id,
            build_tag=release_identifier,
            branch=release_identifier,
            commit_number=commit,
        )
        build_id = build["id"]
    except Exception as e:
        print(f"      ERROR creating build for {subsystem_name}: {e}", file=sys.stderr)
        return None

    # Add job execution steps
    subsystem_type = subsystem_name.split("_", 1)[1]  # "Client", "Server", "Database"
    jobs = SUBSYSTEM_JOBS.get(subsystem_type, [])
    start_hour = BUILD_START_HOURS.get(subsystem_type, 6)
    booking_date = booking_start_str[:10]  # "2026-05-06"

    step_start = datetime.fromisoformat(f"{booking_date}T{start_hour:02d}:00:00")
    for job_name in jobs:
        step_end = step_start + timedelta(minutes=JOB_DURATION_MINUTES)
        try:
            tools["add_build_job_execution"](
                build_id=build_id,
                job_name=job_name,
                status="Success",
                application=subsystem_name,
                reference=release_identifier,
                start_time=step_start.isoformat(),
                end_time=step_end.isoformat(),
            )
        except Exception as e:
            print(f"      WARNING: job '{job_name}' failed: {e}", file=sys.stderr)
        step_start = step_end

    return build_id


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="Demo lifecycle simulator")
    parser.add_argument("--dry-run", action="store_true",
                        help="Log what would be done without making any API writes")
    args = parser.parse_args()
    dry_run = args.dry_run

    now = datetime.now()
    today = now.date()
    timestamp = now.strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{timestamp}] Demo lifecycle simulator {'(DRY RUN) ' if dry_run else ''}starting")

    tools = _build_registry()._tools
    errors = 0

    # -----------------------------------------------------------------------
    # Load lookups
    # -----------------------------------------------------------------------
    print("Loading lookups...")

    release_statuses = tools["get_lookup_values"](lookup_type="ReleaseStatusType")
    completed_release_status_id = _find_lookup(release_statuses, "completed")
    if not completed_release_status_id:
        print("ERROR: cannot find 'Completed' in ReleaseStatusType", file=sys.stderr)
        sys.exit(1)

    approved_release_status_id = _find_lookup(release_statuses, "approved")
    if not approved_release_status_id:
        print("WARNING: cannot find 'Approved' in ReleaseStatusType — SIT status update skipped", file=sys.stderr)

    change_statuses = tools["get_lookup_values"](lookup_type="ChangeStatus")
    done_change_status_id = _find_lookup(change_statuses, "done")
    if not done_change_status_id:
        print("ERROR: cannot find 'Done' in ChangeStatus", file=sys.stderr)
        sys.exit(1)

    cr_types = tools["get_lookup_values"](lookup_type="ChangeRequestType")
    # Prefer "Software Deployment - Test"; fall back to first available
    tecr_type_id = (
        _find_lookup(cr_types, "software deployment", "test")
        or _find_lookup(cr_types, "software deployment")
        or (cr_types[0]["id"] if cr_types else None)
    )

    cr_statuses = tools["get_lookup_values"](lookup_type="ChangeRequestStatus")
    tecr_inprogress_id = (
        _find_lookup(cr_statuses, "in progress")
        or _find_lookup(cr_statuses, "inprogress")
        or _find_lookup(cr_statuses, "open")
    )
    tecr_completed_id = _find_lookup(cr_statuses, "completed")

    users = tools["get_users"]()
    default_user_id = next(
        (u["id"] for u in users if "peter.gross" in u.get("userName", "").lower()),
        users[0]["id"] if users else None,
    )

    # Work item names: workItemNameID → name ("SIT", "UAT", etc.)
    work_items = tools["get_work_item_names"]()
    work_item_name_map = {wi["id"]: wi["name"] for wi in work_items}

    all_systems = tools["search_systems"]()
    system_map = {s["name"]: s["id"] for s in all_systems}

    all_envs = tools["search_environments"]()
    env_id_map = {e["id"]: e for e in all_envs}

    # -----------------------------------------------------------------------
    # Step 1: Close past releases + their changes
    # -----------------------------------------------------------------------
    print("\n--- Step 1: Closing past releases ---")

    all_releases = tools["search_releases"](full=True)

    for release in all_releases:
        impl_date = _parse_date(release.get("implementationDate", ""))
        if not impl_date or impl_date > today:
            continue

        rel_id = release["id"]
        rel_name = release.get("identifier") or release.get("name", rel_id)

        # Only touch demo releases, not legacy instance data
        if not any(rel_name.startswith(p) for p in DEMO_PREFIXES):
            continue

        current_status = (
            release.get("releaseStatusType", "")
            or release.get("releaseStatusTypeName", "")
        ).lower()
        if current_status == "completed":
            continue
        print(f"  Completing: {rel_name} (impl: {impl_date}, status: {current_status or '?'})")

        if not dry_run:
            try:
                tools["update_release"](
                    release_id=rel_id,
                    release_status=completed_release_status_id,
                )
            except Exception as e:
                print(f"    ERROR updating release: {e}", file=sys.stderr)
                errors += 1
                continue

        # Complete all remaining criteria on the release
        _complete_criteria(tools, rel_id, None, dry_run,
                           completed_date=release.get("implementationDate", "")[:19] or None)

        # Fetch changes linked to this release via /releases/{id}/changes
        # Each item has targetRelease/actualDeliveryRelease booleans confirming the link.
        # We only update changes that are explicitly marked as targetRelease for this
        # release to avoid accidentally touching changes from other releases.
        try:
            raw = api_get(f"/releases/{rel_id}/changes")
            linked_changes = raw if isinstance(raw, list) else raw.get("resultSet", raw.get("result", []))
        except Exception as e:
            print(f"    WARNING: could not fetch changes: {e}", file=sys.stderr)
            linked_changes = []

        # Safety cap: if we somehow get an implausibly large list, skip the batch
        if len(linked_changes) > 200:
            print(f"    WARNING: {len(linked_changes)} changes returned for {rel_name} — skipping change updates (unexpected count)", file=sys.stderr)
            linked_changes = []

        for change in linked_changes:
            # Only update if this release is explicitly a target/delivery release for this change
            if not (change.get("targetRelease") or change.get("actualDeliveryRelease")):
                continue
            c_status = change.get("changeStatus", "").lower()
            if c_status == "done":
                continue
            c_name = change.get("changeName", change["id"])
            print(f"    → Done: {c_name}")
            if not dry_run:
                try:
                    tools["update_change"](
                        change_id=change["id"],
                        change_status=done_change_status_id,
                    )
                except Exception as e:
                    print(f"      ERROR: {e}", file=sys.stderr)
                    errors += 1

    # -----------------------------------------------------------------------
    # Step 2: Process past SIT and UAT bookings
    # -----------------------------------------------------------------------
    print("\n--- Step 2: Processing SIT/UAT bookings ---")

    # Fetch only 2026 bookings that have already started (scoped to demo data year)
    booking_filter = (
        f"`startDate` >= `2026-01-01` and "
        f"`startDate` <= `{today.strftime('%Y-%m-%dT23:59:59')}`"
    )
    all_bookings = tools["search_bookings"](filter=booking_filter)
    release_map = {r["id"]: r for r in all_releases}

    # Build phase_id → phase name map using release phases.
    # Bookings store the release-phase instance id; each phase has a workItemNameID
    # that maps to the global work item name ("SIT", "UAT", etc.).
    print("  Loading release phases for phase-name resolution...")
    phase_name_map: dict[str, str] = {}
    seen_release_ids: set = set()
    for booking in all_bookings:
        rid = booking.get("releaseId", "")
        if rid and rid != NIL_UUID and rid not in seen_release_ids:
            seen_release_ids.add(rid)
            try:
                phases = tools["get_release_phases"](release_id=rid)
                for ph in phases:
                    wi_id = ph.get("workItemNameID", "")
                    ph_name = work_item_name_map.get(wi_id, "")
                    if ph_name:
                        phase_name_map[ph["id"]] = ph_name
            except Exception as e:
                print(f"    WARNING: get_release_phases({rid}) failed: {e}", file=sys.stderr)

    # Track releases that have already received their phase-start actions so
    # we only fire them once per release even if multiple bookings exist.
    processed_sit_releases: set[str] = set()
    processed_uat_releases: set[str] = set()

    for booking in all_bookings:
        start_str = booking.get("startDate", "")
        start_date = _parse_date(start_str)
        if not start_date or start_date > today:
            continue  # Booking hasn't started yet

        release_id = booking.get("releaseId", "")
        if not release_id or release_id == NIL_UUID:
            continue

        env_id = booking.get("environmentId", "")
        if not env_id or env_id == NIL_UUID:
            continue

        phase_id = booking.get("phaseId", "")
        phase_name = phase_name_map.get(phase_id, "")
        phase_upper = phase_name.upper()
        if "SIT" not in phase_upper and "UAT" not in phase_upper:
            continue

        env_obj = env_id_map.get(env_id)
        if not env_obj:
            continue
        env_name = env_obj.get("name", "")

        # Derive system from environment name: "CRM_SIT" → "CRM"
        system_name = env_name.split("_")[0]
        subsystems = SUBSYSTEM_MAP.get(system_name)
        if not subsystems:
            continue

        release = release_map.get(release_id)
        if not release:
            continue
        release_identifier = release.get("identifier") or release.get("name", "")

        # Build number from release identifier: "CRM_2026_R05" → 5
        try:
            build_number = int(release_identifier.split("_R")[-1])
        except (ValueError, IndexError):
            build_number = 1

        phase_label = "SIT" if "SIT" in phase_upper else "UAT"
        booking_date = _local_date_str(start_str)  # local date for titles
        end_date = _parse_date(booking.get("endDate", ""))
        booking_ended = end_date is not None and end_date <= today
        print(f"\n  {env_name} / {release_identifier} / {phase_label} (start: {booking_date}, ended: {booking_ended})")

        # --- Phase-start actions (once per release) ---

        if phase_label == "SIT" and release_id not in processed_sit_releases:
            processed_sit_releases.add(release_id)

            # Set release status to Approved (unless already at Approved or beyond)
            if approved_release_status_id:
                current_status = (
                    release.get("releaseStatusType", "")
                    or release.get("releaseStatusTypeName", "")
                ).lower()
                if "approved" not in current_status and "completed" not in current_status:
                    print(f"  [SIT] Setting {release_identifier} → Approved")
                    if not dry_run:
                        try:
                            tools["update_release"](
                                release_id=release_id,
                                release_status=approved_release_status_id,
                            )
                        except Exception as e:
                            print(f"    ERROR setting Approved: {e}", file=sys.stderr)
                            errors += 1

            # Complete sign-off criteria for SIT
            print(f"  [SIT] Completing sign-off criteria for {release_identifier}")
            _complete_criteria(
                tools, release_id,
                [
                    "dependan",           # "Dependancies signed off" (intentional typo in data)
                    "scope signed",       # "Scope Signed Off"
                    "sit regression",     # "SIT Regression Test Signed off"
                ],
                dry_run,
                completed_date=booking.get("startDate", "")[:19] or None,
            )

        elif phase_label == "UAT" and release_id not in processed_uat_releases:
            processed_uat_releases.add(release_id)

            # Complete UAT sign-off criterion
            print(f"  [UAT] Completing sign-off criteria for {release_identifier}")
            _complete_criteria(
                tools, release_id,
                ["uat regression"],     # "UAT Regression testing signed off"
                dry_run,
                completed_date=booking.get("startDate", "")[:19] or None,
            )

        for subsystem_name in subsystems:
            subsystem_id = system_map.get(subsystem_name)
            if not subsystem_id:
                print(f"    WARNING: subsystem '{subsystem_name}' not in system map — skipping")
                continue

            tecr_title = f"{subsystem_name}_{release_identifier}_{phase_label}_{booking_date}"

            # Idempotency: skip if TECR already exists
            try:
                existing_tecrs = tools["search_tecrs"](
                    filter=f"`Title` = `{tecr_title}`"
                )
            except Exception as e:
                print(f"    WARNING: TECR search failed ({e}) — skipping {tecr_title}")
                continue

            if existing_tecrs:
                if booking_ended and tecr_completed_id:
                    for existing_tecr in existing_tecrs:
                        if existing_tecr.get("crStatusID") == tecr_completed_id:
                            print(f"    SKIP (exists, already Completed): {tecr_title}")
                        else:
                            print(f"    → Completing TECR: {tecr_title}")
                            if not dry_run:
                                try:
                                    tools["update_tecr"](
                                        tecr_id=existing_tecr["id"],
                                        cr_status=tecr_completed_id,
                                    )
                                except Exception as e:
                                    print(f"      ERROR completing TECR: {e}", file=sys.stderr)
                                    errors += 1
                else:
                    print(f"    SKIP (exists): {tecr_title}")
                continue

            print(f"    → {tecr_title}")

            if dry_run:
                print(f"      [DRY RUN] would create build + TECR")
                continue

            # Find or create the build
            build_id = _find_build(tools, subsystem_id, release_identifier)
            if build_id:
                print(f"      Reusing build: {build_id}")
            elif phase_label == "UAT":
                # UAT should reuse the SIT build; create if missing
                print(f"      WARNING: no SIT build found — creating now")
                build_id = _create_build_with_jobs(
                    tools, subsystem_id, subsystem_name, build_number,
                    release_id, release_identifier, start_str,
                )
            else:
                # SIT: create fresh build
                build_id = _create_build_with_jobs(
                    tools, subsystem_id, subsystem_name, build_number,
                    release_id, release_identifier, start_str,
                )

            if not build_id:
                errors += 1
                continue

            # Create TECR
            try:
                tecr = tools["create_tecr"](
                    title=tecr_title,
                    release=release_id,
                    user=default_user_id,
                    cr_type=tecr_type_id,
                    cr_status=tecr_inprogress_id,
                    start_date=booking.get("startDate"),
                    due_date=booking.get("endDate"),
                )
                tecr_id = tecr["id"]
                print(f"      Created TECR: {tecr_id}")
            except Exception as e:
                print(f"      ERROR creating TECR: {e}", file=sys.stderr)
                errors += 1
                continue

            # Link environment to TECR
            try:
                tools["link_tecr_environment"](
                    tecr_id=tecr_id,
                    environment=env_id,
                    initial_status=tecr_inprogress_id,
                    build_id=build_id,
                    final_status=tecr_completed_id,
                )
                print(f"      Linked: {env_name}")
            except Exception as e:
                print(f"      ERROR linking environment: {e}", file=sys.stderr)
                errors += 1

            # If the booking has already ended, complete the TECR immediately
            if booking_ended and tecr_completed_id:
                print(f"      → Completing TECR (booking already ended)")
                if not dry_run:
                    try:
                        tools["update_tecr"](
                            tecr_id=tecr_id,
                            cr_status=tecr_completed_id,
                        )
                    except Exception as e:
                        print(f"      ERROR completing TECR: {e}", file=sys.stderr)
                        errors += 1

    # -----------------------------------------------------------------------
    # Summary
    # -----------------------------------------------------------------------
    done_ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"\n[{done_ts}] Done — {'DRY RUN, ' if dry_run else ''}{errors} error(s)")
    if errors:
        sys.exit(1)


if __name__ == "__main__":
    main()
