"""
System tools — CRUD operations for Plutora systems and subsystems.

Name-aware parameters: organization and parent systems can be passed by name
instead of UUID. search_systems returns a slim projection by default; pass
full=True for the complete record.
"""

from mcp.server.fastmcp import FastMCP

from plutora_client import api_get, api_get_all, api_post, api_put, unwrap

from ._resolve import (
    build_custom_fields_payload,
    resolve_organization,
    resolve_systems,
)
from . import _trim


def register(mcp: FastMCP) -> None:

    @mcp.tool()
    def search_systems(filter: str = None, full: bool = False) -> list[dict]:
        """
        Search Plutora systems. Returns a slim projection by default; pass
        full=True for the complete record.

        filter: OData-style filter, e.g.:
          `name` = `CRM`
          `status` = `Active`
        Leave empty to return all systems.
        """
        params = {"filter": filter} if filter else None
        return _trim.systems(api_get_all("/systems", params=params), full)

    @mcp.tool()
    def get_system(system_id: str) -> dict:
        """
        Get a single Plutora system by its UUID, including additionalInformation.
        """
        return api_get(f"/systems/{system_id}")

    @mcp.tool()
    def create_system(
        name: str,
        status: str = "Active",
        vendor: str = "In House",
        description: str = "",
        organization: str = None,
        parents: list[str] = None,
    ) -> dict:
        """
        Create a new Plutora system. Returns the created system object with its id.

        organization: org name or UUID.
        parents:      list of parent system names or UUIDs — set this to create
                      a subsystem.
        """
        body: dict = {
            "name": name,
            "status": status,
            "vendor": vendor,
            "description": description,
        }
        org_id = resolve_organization(organization)
        if org_id:
            body["organizationId"] = org_id
        parent_ids = resolve_systems(parents)
        if parent_ids:
            body["parentIds"] = parent_ids
        return api_post("/systems", body)

    @mcp.tool()
    def update_system(
        system_id: str,
        name: str = None,
        status: str = None,
        vendor: str = None,
        description: str = None,
        organization: str = None,
        parents: list[str] = None,
    ) -> dict:
        """
        Update an existing Plutora system. Only provided fields are changed.
        Performs a GET + merge + PUT (Plutora requires full-object replacement).

        organization and parents accept names or UUIDs.
        """
        existing = api_get(f"/systems/{system_id}")
        updates = {k: v for k, v in {
            "name": name,
            "status": status,
            "vendor": vendor,
            "description": description,
            "organizationId": resolve_organization(organization),
            "parentIds": resolve_systems(parents),
        }.items() if v is not None}
        merged = {**existing, **updates}
        return api_put(f"/systems/{system_id}", merged)

    @mcp.tool()
    def set_system_custom_fields(
        system_id: str,
        fields: dict,
    ) -> dict:
        """
        Set custom field values on a system.

        fields: map of custom field name to value, e.g.
          {"Deployment Tier": "Tier 1", "Owner Squad": "Platform"}

        Field IDs and data types are looked up automatically. The entire
        additionalInformation array is replaced — include every field you want
        to keep.
        """
        payload = build_custom_fields_payload("SystemCustomField", fields)
        return api_put(f"/systems/{system_id}/additionalInformation", payload)
