"""
Change tools — CRUD for Plutora changes, plus release and system linking.

Name-aware parameters: type, status, priority, delivery_risk, theme, users,
organization, release, and system can all be passed by name instead of UUID.

Important API quirks:
  - Linking a change to a release is a separate PUT call, not part of the create body.
  - additionalInformation can be included inline in the POST body for changes.
  - Update merges additionalInformation entries by field id.
"""

from mcp.server.fastmcp import FastMCP

from plutora_client import api_get, api_get_all, api_post, api_put, unwrap

from ._resolve import (
    build_custom_fields_payload,
    resolve_lookup,
    resolve_organization,
    resolve_release,
    resolve_system,
    resolve_user,
)
from . import _trim


def _merge_additional_info(existing: list, updates: list) -> list:
    """Merge additionalInformation lists, updating entries by id."""
    merged = {item["id"]: item for item in existing}
    for item in updates:
        merged[item["id"]] = item
    return list(merged.values())


def register(mcp: FastMCP) -> None:

    @mcp.tool()
    def search_changes(filter: str = None, full: bool = False) -> list[dict]:
        """
        Search Plutora changes. Returns a slim projection by default; pass
        full=True for the complete record.

        filter: OData-style filter, e.g.:
          `Jira Key` = `CRM-0001`
          `name` = `My Change`
        Leave empty to return all changes.
        """
        params = {"filter": filter} if filter else None
        return _trim.changes(api_get_all("/changes", params=params), full)

    @mcp.tool()
    def get_change(change_id: str) -> dict:
        """
        Get a single change by UUID, including additionalInformation.
        """
        return api_get(f"/changes/{change_id}")

    @mcp.tool()
    def create_change(
        name: str,
        organization: str = None,
        change_type: str = None,
        change_status: str = None,
        change_priority: str = None,
        change_delivery_risk: str = None,
        change_theme: str = None,
        raised_by: str = None,
        assigned_to: str = None,
        description: str = "",
        business_value_score: int = 0,
        additional_information: list[dict] = None,
    ) -> dict:
        """
        Create a new Plutora change. Returns the created object with its id.

        All of organization, change_type, change_status, change_priority,
        change_delivery_risk, change_theme, raised_by and assigned_to accept
        either the display name (resolved via cached lookups) or a UUID.

        additional_information: list of custom field objects. See
        set_change_custom_fields() for the simpler {name: value} form.
        """
        body: dict = {
            "name": name,
            "description": description,
            "businessValueScore": business_value_score,
        }
        id_map = {
            "organizationId": resolve_organization(organization),
            "changeTypeId": resolve_lookup("ChangeType", change_type),
            "changeStatusId": resolve_lookup("ChangeStatus", change_status),
            "changePriorityId": resolve_lookup("ChangePriority", change_priority),
            "changeDeliveryRiskId": resolve_lookup("ChangeDeliveryRisk", change_delivery_risk),
            "changeThemeId": resolve_lookup("ChangeTheme", change_theme),
            "raisedById": resolve_user(raised_by),
            "assignedToId": resolve_user(assigned_to),
        }
        for key, val in id_map.items():
            if val:
                body[key] = val
        if additional_information:
            body["additionalInformation"] = additional_information
        return api_post("/changes", body)

    @mcp.tool()
    def update_change(
        change_id: str,
        name: str = None,
        organization: str = None,
        change_type: str = None,
        change_status: str = None,
        change_priority: str = None,
        change_delivery_risk: str = None,
        change_theme: str = None,
        raised_by: str = None,
        assigned_to: str = None,
        description: str = None,
        business_value_score: int = None,
        additional_information: list[dict] = None,
    ) -> dict:
        """
        Update an existing change. Only provided fields are changed.
        Performs GET + merge + PUT. additionalInformation entries are merged by id.

        Name-aware: type/status/priority/risk/theme/users/organization accept
        names or UUIDs.
        """
        existing = api_get(f"/changes/{change_id}")
        updates = {k: v for k, v in {
            "name": name,
            "description": description,
            "businessValueScore": business_value_score,
            "organizationId": resolve_organization(organization),
            "changeTypeId": resolve_lookup("ChangeType", change_type),
            "changeStatusId": resolve_lookup("ChangeStatus", change_status),
            "changePriorityId": resolve_lookup("ChangePriority", change_priority),
            "changeDeliveryRiskId": resolve_lookup("ChangeDeliveryRisk", change_delivery_risk),
            "changeThemeId": resolve_lookup("ChangeTheme", change_theme),
            "raisedById": resolve_user(raised_by),
            "assignedToId": resolve_user(assigned_to),
        }.items() if v is not None}
        merged = {**existing, **updates}
        if additional_information:
            existing_ai = existing.get("additionalInformation") or []
            merged["additionalInformation"] = _merge_additional_info(
                existing_ai, additional_information
            )
        return api_put(f"/changes/{change_id}", merged)

    @mcp.tool()
    def set_change_custom_fields(
        change_id: str,
        fields: dict,
    ) -> dict:
        """
        Set custom field values on a change.

        fields: map of custom field name to value, e.g.
          {"Jira Key": "CRM-0001", "Risk Score": "3"}

        Field IDs and data types are looked up automatically.
        """
        payload = build_custom_fields_payload("ChangeCustomField", fields)
        return api_put(f"/changes/{change_id}/additionalInformation", payload)

    @mcp.tool()
    def link_change_to_release(
        change_id: str,
        release: str,
        target_release: bool = True,
        actual_delivery_release: bool = True,
    ) -> dict:
        """
        Link a change to a release as a delivery release.
        This is a separate call — not part of create_change.

        release: release identifier/name or UUID.
        target_release:          Mark as the planned delivery release.
        actual_delivery_release: Mark as the actual delivery release.
        """
        release_id = resolve_release(release)
        body = {
            "releaseId": release_id,
            "targetRelease": target_release,
            "actualDeliveryRelease": actual_delivery_release,
        }
        return api_put(f"/changes/{change_id}/deliveryReleases/{release_id}", body)

    @mcp.tool()
    def link_change_to_system(
        change_id: str,
        system: str,
    ) -> dict:
        """
        Associate a system with a change.

        system: system name or UUID.
        """
        return api_post(
            f"/changes/{change_id}/systems",
            {"systemId": resolve_system(system)},
        )
