"""
Environment tools — CRUD for Plutora environments and their hosts.

Name-aware parameters: linked system, environment status, usage work item,
environment group and organization accept names instead of UUIDs.

Important API quirks:
  - linked_system maps to "linkedSystemId" (NOT "systemId")
  - environment_status, usage_work_item, and is_shared_environment
    are all mandatory on create
"""

from mcp.server.fastmcp import FastMCP

from plutora_client import api_get, api_get_all, api_post, api_post_form, api_put, unwrap

from ._resolve import (
    build_custom_fields_payload,
    resolve_env_group,
    resolve_lookup,
    resolve_organization,
    resolve_system,
)
from . import _trim


def register(mcp: FastMCP) -> None:

    @mcp.tool()
    def search_environments(filter: str = None, full: bool = False) -> list[dict]:
        """
        Search Plutora environments. Returns a slim projection by default;
        pass full=True for the complete record.

        filter: OData-style filter, e.g.:
          `name` = `CRM_SIT`
          `status` = `Active`
        Leave empty to return all environments.
        """
        params = {"filter": filter} if filter else None
        return _trim.environments(api_get_all("/environments", params=params), full)

    @mcp.tool()
    def get_environment(environment_id: str) -> dict:
        """
        Get a single environment by UUID, including additionalInformation.
        """
        return api_get(f"/environments/{environment_id}")

    @mcp.tool()
    def create_environment(
        name: str,
        linked_system: str,
        environment_status: str,
        usage_work_item: str,
        is_shared_environment: bool = False,
        environment_group: str = None,
        organization: str = None,
        description: str = "",
        vendor: str = "In House",
        url: str = "",
        color: str = "#9F56B3",
    ) -> dict:
        """
        Create a new Plutora environment. Returns the created object with its id.

        linked_system:        System name or UUID this environment belongs to.
        environment_status:   EnvironmentStatus name (e.g. "Active") or UUID.
        usage_work_item:      UsedForWorkItem name (e.g. "SIT") or UUID.
        is_shared_environment: Required boolean.
        environment_group:    Env group name or UUID (optional).
        organization:         Organization name or UUID (optional).
        """
        body: dict = {
            "name": name,
            "description": description,
            "vendor": vendor,
            "url": url,
            "color": color,
            "isSharedEnvironment": is_shared_environment,
            "linkedSystemId": resolve_system(linked_system),
            "environmentStatusId": resolve_lookup("EnvironmentStatus", environment_status),
            "usageWorkItemId": resolve_lookup("UsedForWorkItem", usage_work_item),
        }
        group_id = resolve_env_group(environment_group)
        if group_id:
            body["environmentGroupId"] = group_id
        org_id = resolve_organization(organization)
        if org_id:
            body["organizationId"] = org_id
        return api_post("/environments", body)

    @mcp.tool()
    def update_environment(
        environment_id: str,
        name: str = None,
        linked_system: str = None,
        environment_status: str = None,
        usage_work_item: str = None,
        is_shared_environment: bool = None,
        environment_group: str = None,
        organization: str = None,
        description: str = None,
        vendor: str = None,
        url: str = None,
        color: str = None,
    ) -> dict:
        """
        Update an existing environment. Only provided fields are changed.
        Performs GET + merge + PUT (Plutora requires full-object replacement).

        All name-based parameters accept either a name or UUID.
        """
        existing = api_get(f"/environments/{environment_id}")
        updates = {k: v for k, v in {
            "name": name,
            "description": description,
            "vendor": vendor,
            "url": url,
            "color": color,
            "isSharedEnvironment": is_shared_environment,
            "linkedSystemId": resolve_system(linked_system),
            "environmentStatusId": resolve_lookup("EnvironmentStatus", environment_status),
            "usageWorkItemId": resolve_lookup("UsedForWorkItem", usage_work_item),
            "environmentGroupId": resolve_env_group(environment_group),
            "organizationId": resolve_organization(organization),
        }.items() if v is not None}
        merged = {**existing, **updates}
        return api_put(f"/environments/{environment_id}", merged)

    @mcp.tool()
    def set_environment_custom_fields(
        environment_id: str,
        fields: dict,
    ) -> dict:
        """
        Set custom field values on an environment.

        fields: map of custom field name to value, e.g.
          {"Owner Squad": "Platform", "Region": "eu-west-2"}
        """
        payload = build_custom_fields_payload("EnvironmentCustomField", fields)
        return api_put(f"/environments/{environment_id}/additionalInformation", payload)

    @mcp.tool()
    def get_hosts(environment_id: str, full: bool = False) -> list[dict]:
        """
        Return all hosts registered on the given environment.
        Slim projection by default; pass full=True for complete records.
        """
        data = api_get("/Hosts", params={"filter": f"`environmentID` = `{environment_id}`"})
        return _trim.hosts(unwrap(data), full)

    @mcp.tool()
    def create_host(environment_id: str, name: str) -> dict:
        """
        Create a host on an environment. Returns the created host with its id.
        """
        return api_post("/Hosts", {"name": name, "environmentID": environment_id})

    @mcp.tool()
    def set_environment_health_check(
        environment_id: str,
        health: int,
        test_name: str = "Health Check",
    ) -> dict:
        """
        Set the health check status for an environment.

        environment_id: UUID of the environment.
        health:         1 = healthy, 2 = unhealthy.
        test_name:      Label for the check (default: "Health Check").

        Uses POST /environmentHealthCheck with multipart form data (not JSON).
        """
        return api_post_form("/environmentHealthCheck", {
            "environmentId": environment_id,
            "health": health,
            "testName": test_name,
        })
