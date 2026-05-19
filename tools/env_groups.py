"""
Environment group tools — CRUD for Plutora environment groups.

Name-aware: organization accepts a name instead of UUID.
"""

from mcp.server.fastmcp import FastMCP

from plutora_client import api_get, api_get_all, api_post, api_put, unwrap

from ._resolve import resolve_organization
from . import _trim


def register(mcp: FastMCP) -> None:

    @mcp.tool()
    def search_env_groups(filter: str = None, full: bool = False) -> list[dict]:
        """
        Search Plutora environment groups. Slim projection by default;
        pass full=True for the complete record.

        filter: OData-style filter, e.g. `name` = `demo_sit`
        Leave empty to return all groups.
        """
        params = {"filter": filter} if filter else None
        return _trim.env_groups(api_get_all("/environmentGroups", params=params), full)

    @mcp.tool()
    def get_env_group(group_id: str) -> dict:
        """
        Get a single environment group by UUID.
        """
        return api_get(f"/environmentGroups/{group_id}")

    @mcp.tool()
    def create_env_group(
        name: str,
        description: str = "",
        color: str = "#9F56B3",
        organization: str = None,
    ) -> dict:
        """
        Create a new environment group. Returns the created object with its id.

        organization: Organization name or UUID (optional).
        """
        body: dict = {
            "name": name,
            "description": description,
            "color": color,
        }
        org_id = resolve_organization(organization)
        if org_id:
            body["organizationId"] = org_id
        return api_post("/environmentGroups", body)

    @mcp.tool()
    def update_env_group(
        group_id: str,
        name: str = None,
        description: str = None,
        color: str = None,
        organization: str = None,
    ) -> dict:
        """
        Update an existing environment group. Only provided fields are changed.
        Performs GET + merge + PUT. organization accepts name or UUID.
        """
        existing = api_get(f"/environmentGroups/{group_id}")
        updates = {k: v for k, v in {
            "name": name,
            "description": description,
            "color": color,
            "organizationId": resolve_organization(organization),
        }.items() if v is not None}
        merged = {**existing, **updates}
        return api_put(f"/environmentGroups/{group_id}", merged)
