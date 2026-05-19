"""
TECR (Technical Environment Change Request) tools.

Name-aware parameters: release, user, cr_type, cr_status, environment accept
names/identifiers instead of UUIDs.

Important API quirks:
  - Uses "title" not "name"
  - release is "projectID" (not "releaseId")
  - type is "crTypeID", status is "crStatusID"
  - user is "userID"
  - Linking an environment requires a two-step POST then PUT sequence
  - createdDate should mirror startDate on create
"""

from mcp.server.fastmcp import FastMCP

from plutora_client import api_get, api_get_all, api_post, api_put, unwrap

from ._resolve import (
    build_custom_fields_payload,
    resolve_environment,
    resolve_lookup,
    resolve_release,
    resolve_user,
)
from . import _trim


def register(mcp: FastMCP) -> None:

    @mcp.tool()
    def search_tecrs(filter: str = None, full: bool = False) -> list[dict]:
        """
        Search Plutora TECRs. Returns a slim projection by default; pass
        full=True for the complete record.

        filter: OData-style filter, e.g.:
          `Title` = `CRM_Client_CRM_2026_R01_SIT_2026-01-07`
        Leave empty to return all TECRs.
        """
        params = {"filter": filter} if filter else None
        return _trim.tecrs(api_get_all("/TECRs", params=params), full)

    @mcp.tool()
    def get_tecr(tecr_id: str) -> dict:
        """
        Get a single TECR by UUID.
        """
        return api_get(f"/TECRs/{tecr_id}")

    @mcp.tool()
    def create_tecr(
        title: str,
        release: str = None,
        user: str = None,
        cr_type: str = None,
        cr_status: str = None,
        start_date: str = None,
        due_date: str = None,
        description: str = "",
        is_show_on_scheduler: bool = True,
    ) -> dict:
        """
        Create a new TECR. Returns the created object with its id.

        title:       Display title, e.g. "CRM_Client_CRM_2026_R05_SIT_2026-06-01".
        release:     Release identifier/name or UUID (stored as projectID).
        user:        User name/email or UUID (stored as userID).
        cr_type:     ChangeRequestType name or UUID.
        cr_status:   ChangeRequestStatus name or UUID.
        start_date:  ISO 8601, e.g. "2026-06-01T09:00:00".
        due_date:    ISO 8601, e.g. "2026-06-15T17:00:00".
        """
        body: dict = {
            "title": title,
            "description": description,
            "isShowOnScheduler": is_show_on_scheduler,
            "environments": [],
        }
        id_map = {
            "projectID": resolve_release(release),
            "userID": resolve_user(user),
            "crTypeID": resolve_lookup("ChangeRequestType", cr_type),
            "crStatusID": resolve_lookup("ChangeRequestStatus", cr_status),
        }
        for key, val in id_map.items():
            if val:
                body[key] = val
        if start_date:
            body["startDate"] = start_date
            body["createdDate"] = start_date
        if due_date:
            body["dueDate"] = due_date
        return api_post("/TECRs", body)

    @mcp.tool()
    def update_tecr(
        tecr_id: str,
        title: str = None,
        release: str = None,
        user: str = None,
        cr_type: str = None,
        cr_status: str = None,
        start_date: str = None,
        due_date: str = None,
        description: str = None,
    ) -> dict:
        """
        Update an existing TECR. Only provided fields are changed.
        Performs GET + merge + PUT. All name-based params accept names or UUIDs.
        """
        existing = api_get(f"/TECRs/{tecr_id}")
        updates = {k: v for k, v in {
            "title": title,
            "description": description,
            "projectID": resolve_release(release),
            "userID": resolve_user(user),
            "crTypeID": resolve_lookup("ChangeRequestType", cr_type),
            "crStatusID": resolve_lookup("ChangeRequestStatus", cr_status),
            "startDate": start_date,
            "dueDate": due_date,
        }.items() if v is not None}
        merged = {**existing, **updates}
        return api_put(f"/TECRs/{tecr_id}", merged)

    @mcp.tool()
    def set_tecr_custom_fields(
        tecr_id: str,
        fields: dict,
    ) -> dict:
        """
        Set custom field values on a TECR.

        fields: map of custom field name to value, e.g.
          {"Change Reference": "CHG-1234"}
        """
        payload = build_custom_fields_payload("ChangeRequestCustomField", fields)
        return api_put(f"/TECRs/{tecr_id}/additionalInformation", payload)

    @mcp.tool()
    def link_tecr_environment(
        tecr_id: str,
        environment: str,
        initial_status: str = None,
        build_id: str = None,
        final_status: str = None,
    ) -> dict:
        """
        Link an environment to a TECR (two-step: POST then PUT).

        environment:     Environment name or UUID.
        initial_status:  ChangeRequestStatus name/UUID for the initial status.
        build_id:        UUID of the build to stamp on the environment (optional).
        final_status:    Second status — triggers Plutora to stamp the build
                         number onto the environment (optional).

        Step 1: POST /TECRs/{id}/Environments/{env_id}  — registers the link
        Step 2: PUT  /TECRs/{id}/Environments/{env_id}  — sets build and status
        Step 3: (optional) second PUT with final_status — stamps build number
        """
        environment_id = resolve_environment(environment)
        initial_status_id = resolve_lookup("ChangeRequestStatus", initial_status)
        final_status_id = resolve_lookup("ChangeRequestStatus", final_status)

        # Step 1: register the environment link
        post_body: dict = {}
        if initial_status_id:
            post_body["statusId"] = initial_status_id
        api_post(f"/TECRs/{tecr_id}/Environments/{environment_id}", post_body)

        # Step 2: set build and status
        put_body: dict = {"environmentId": environment_id}
        if initial_status_id:
            put_body["statusId"] = initial_status_id
        if build_id:
            put_body["subsystemBuilds"] = [{"buildId": build_id}]
        result = api_put(f"/TECRs/{tecr_id}/Environments/{environment_id}", put_body)

        # Step 3 (optional): apply final status to stamp build number
        if final_status_id and final_status_id != initial_status_id:
            put_body["statusId"] = final_status_id
            result = api_put(f"/TECRs/{tecr_id}/Environments/{environment_id}", put_body)

        return result
