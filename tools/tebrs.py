"""
TEBR (Technical Environment Booking Request) tools.

Name-aware parameters: status, type, users, release, environment, phase
accept names/identifiers instead of UUIDs.

Important API quirks:
  - All ID fields use uppercase suffix: statusID, typeID, assignedToID,
    requestorID, releaseID
  - Environments are NOT in the create body — book them separately
  - Booking an environment uses POST /Bookings (not /TEBRs/{id}/environments)
  - phase_id for release TEBRs comes from get_release_phases()
"""

from mcp.server.fastmcp import FastMCP

from plutora_client import api_get, api_get_all, api_post, api_put, unwrap

from ._resolve import (
    build_custom_fields_payload,
    resolve_environment,
    resolve_lookup,
    resolve_phase,
    resolve_release,
    resolve_user,
)
from . import _trim


def register(mcp: FastMCP) -> None:

    @mcp.tool()
    def search_tebrs(filter: str = None, full: bool = False) -> list[dict]:
        """
        Search Plutora TEBRs. Returns a slim projection by default; pass
        full=True for the complete record.

        filter: OData-style filter, e.g. `Title` = `CRM_2026_R01_Bookings`
        Leave empty to return all TEBRs.
        """
        params = {"filter": filter} if filter else None
        return _trim.tebrs(api_get_all("/TEBRs", params=params), full)

    @mcp.tool()
    def get_tebr(tebr_id: str) -> dict:
        """
        Get a single TEBR by UUID.
        """
        return api_get(f"/TEBRs/{tebr_id}")

    @mcp.tool()
    def create_tebr(
        title: str,
        status: str = None,
        type: str = None,
        assigned_to: str = None,
        requestor: str = None,
        release: str = None,
        start_date: str = None,
        end_date: str = None,
        description: str = "",
    ) -> dict:
        """
        Create a new TEBR. Returns the created object with its id.

        title:       Display title, e.g. "CRM_2026_R01_Bookings".
        status:      BookingRequestStatus name or UUID.
        type:        BookingRequestType name or UUID.
        assigned_to: User name/email or UUID.
        requestor:   User name/email or UUID.
        release:     Release identifier/name or UUID.
        start_date:  ISO 8601, e.g. "2026-01-07T06:00:00".
        end_date:    ISO 8601, e.g. "2026-01-21T18:00:00".

        Environments are booked separately via book_tebr_environment().
        """
        body: dict = {
            "title": title,
            "description": description,
            "systems": [],
            "environments": [],
        }
        id_map = {
            "statusID": resolve_lookup("BookingRequestStatus", status),
            "typeID": resolve_lookup("BookingRequestType", type),
            "assignedToID": resolve_user(assigned_to),
            "requestorID": resolve_user(requestor),
            "releaseID": resolve_release(release),
        }
        for key, val in id_map.items():
            if val:
                body[key] = val
        if start_date:
            body["startDate"] = start_date
        if end_date:
            body["endDate"] = end_date
        return api_post("/TEBRs", body)

    @mcp.tool()
    def update_tebr(
        tebr_id: str,
        title: str = None,
        status: str = None,
        type: str = None,
        assigned_to: str = None,
        requestor: str = None,
        release: str = None,
        start_date: str = None,
        end_date: str = None,
        description: str = None,
    ) -> dict:
        """
        Update an existing TEBR. Only provided fields are changed.
        Performs GET + merge + PUT. All name-based params accept names or UUIDs.
        """
        existing = api_get(f"/TEBRs/{tebr_id}")
        updates = {k: v for k, v in {
            "title": title,
            "description": description,
            "statusID": resolve_lookup("BookingRequestStatus", status),
            "typeID": resolve_lookup("BookingRequestType", type),
            "assignedToID": resolve_user(assigned_to),
            "requestorID": resolve_user(requestor),
            "releaseID": resolve_release(release),
            "startDate": start_date,
            "endDate": end_date,
        }.items() if v is not None}
        merged = {**existing, **updates}
        return api_put(f"/TEBRs/{tebr_id}", merged)

    @mcp.tool()
    def set_tebr_custom_fields(
        tebr_id: str,
        fields: dict,
    ) -> dict:
        """
        Set custom field values on a TEBR.

        fields: map of custom field name to value, e.g.
          {"Purpose": "Regression testing"}
        """
        payload = build_custom_fields_payload("BookingRequestCustomField", fields)
        return api_put(f"/TEBRs/{tebr_id}/additionalInformation", payload)

    @mcp.tool()
    def book_tebr_environment(
        tebr_id: str,
        environment: str,
        release: str = None,
        phase: str = None,
    ) -> dict:
        """
        Book an environment against a TEBR. Uses POST /Bookings.

        environment: Environment name or UUID.
        release:     Release identifier/name or UUID (required for release-linked TEBRs).
        phase:       Phase name or UUID (required for release TEBRs). Looked up
                     per-release via get_release_phases(release_id).
        """
        release_id = resolve_release(release)
        body: dict = {
            "isEnvironmentGroup": False,
            "environmentId": resolve_environment(environment),
            "tebrId": tebr_id,
        }
        if release_id:
            body["releaseId"] = release_id
            phase_id = resolve_phase(release_id, phase) if phase else None
            if phase_id:
                body["phaseId"] = phase_id
        return api_post("/Bookings", body)
