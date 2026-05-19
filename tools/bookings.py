"""
Booking tools — search and retrieve environment bookings.

Each booking includes: id, environmentId, releaseId, phaseId,
startDate, endDate, status, state, isEnvironmentGroup.

Resolve phaseId → name using get_work_item_names().
Resolve releaseId → release name using get_release(release_id).
Resolve environmentId → environment name using get_environment(environment_id).

Common filter patterns:
  Active at a point in time:
    `startDate` <= `2026-01-30T09:00:00` and `endDate` >= `2026-01-30T09:00:00`
  Starting within a date range:
    `startDate` >= `2026-01-01` and `startDate` <= `2026-03-31`
  Entirely within a window:
    `startDate` >= `2026-01-01` and `endDate` <= `2026-03-31`
"""

from mcp.server.fastmcp import FastMCP

from plutora_client import api_get, api_get_all

from . import _trim


def register(mcp: FastMCP) -> None:

    @mcp.tool()
    def search_bookings(filter: str = None, full: bool = False) -> list[dict]:
        """
        Search environment bookings. Returns a slim projection by default;
        pass full=True for complete records.

        Each booking includes: id, environmentId, releaseId, phaseId,
        startDate, endDate, status, state, isEnvironmentGroup.

        filter: OData-style filter string. Common patterns:
          Active at a point in time:
            `startDate` <= `2026-01-30T09:00:00` and `endDate` >= `2026-01-30T09:00:00`
          Starting within a date range:
            `startDate` >= `2026-01-01` and `startDate` <= `2026-03-31`
          Entirely within a window:
            `startDate` >= `2026-01-01` and `endDate` <= `2026-03-31`
        Leave empty to return all bookings.
        """
        params = {"filter": filter} if filter else None
        return _trim.bookings(api_get_all("/Bookings", params=params), full)

    @mcp.tool()
    def get_booking(booking_id: str) -> dict:
        """
        Get a single booking by UUID.
        """
        return api_get(f"/Bookings/{booking_id}")
