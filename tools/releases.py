"""
Release tools — CRUD for Plutora releases, plus phase and system linking.

Name-aware parameters: template, organization, release_status, system and
dependency_type accept names instead of UUIDs.

Important API quirks:
  - Create uses POST /releasetemplates/createrelease (not /releases)
  - The key identifier field is "identifier" not "name"
  - Update requires a full GET + merge + PUT
"""

from mcp.server.fastmcp import FastMCP

from plutora_client import api_get, api_get_all, api_post, api_put, unwrap

from ._resolve import (
    build_custom_fields_payload,
    resolve_lookup,
    resolve_organization,
    resolve_release_template,
    resolve_system,
)
from . import _trim


def register(mcp: FastMCP) -> None:

    @mcp.tool()
    def search_releases(filter: str = None, full: bool = False) -> list[dict]:
        """
        Search Plutora releases. Returns a slim projection by default; pass
        full=True for the complete record.

        filter: OData-style filter, e.g.:
          `identifier` = `CRM_2026_R01`
          `name` = `CRM_2026_R01`
          `implementationDate` >= `2026-01-01` and `implementationDate` < `2026-04-01`
        Leave empty to return all releases.
        """
        params = {"filter": filter} if filter else None
        return _trim.releases(api_get_all("/releases", params=params), full)

    @mcp.tool()
    def get_release(release_id: str) -> dict:
        """
        Get a single release by UUID.
        """
        return api_get(f"/releases/{release_id}")

    @mcp.tool()
    def create_release(
        identifier: str,
        name: str,
        template: str = None,
        organization: str = None,
        implementation_date: str = None,
        summary: str = "",
    ) -> dict:
        """
        Create a new Plutora release. Returns the created release with its id.

        identifier:          Short release code, e.g. "CRM_2026_R05".
        name:                Display name (often same as identifier).
        template:            Release template name or UUID.
        organization:        Organization name or UUID.
        implementation_date: ISO 8601 string, e.g. "2026-06-01T09:00:00".

        NOTE: Uses POST /releasetemplates/createrelease, not /releases.
        """
        body: dict = {
            "identifier": identifier,
            "name": name,
            "summary": summary,
        }
        template_id = resolve_release_template(template)
        if template_id:
            body["templateId"] = template_id
        org_id = resolve_organization(organization)
        if org_id:
            body["organizationId"] = org_id
        if implementation_date:
            body["implementationDate"] = implementation_date
        return api_post("/releasetemplates/createrelease", body)

    @mcp.tool()
    def update_release(
        release_id: str,
        identifier: str = None,
        name: str = None,
        summary: str = None,
        implementation_date: str = None,
        organization: str = None,
        release_status: str = None,
    ) -> dict:
        """
        Update an existing release. Only provided fields are changed.
        Performs GET + merge + PUT (Plutora requires full-object replacement).

        organization and release_status accept names or UUIDs.
        """
        existing = api_get(f"/releases/{release_id}")
        updates = {k: v for k, v in {
            "identifier": identifier,
            "name": name,
            "summary": summary,
            "implementationDate": implementation_date,
            "organizationId": resolve_organization(organization),
            "releaseStatusTypeId": resolve_lookup("ReleaseStatusType", release_status),
        }.items() if v is not None}
        merged = {**existing, **updates}
        return api_put(f"/releases/{release_id}", merged)

    @mcp.tool()
    def set_release_custom_fields(
        release_id: str,
        fields: dict,
    ) -> dict:
        """
        Set custom field values on a release.

        fields: map of custom field name to value, e.g.
          {"Business Owner": "Alice", "Deployment Window": "Friday night"}
        """
        payload = build_custom_fields_payload("ReleaseCustomField", fields)
        return api_put(f"/releases/{release_id}/additionalInformation", payload)

    @mcp.tool()
    def link_system_to_release(
        release_id: str,
        system: str,
        dependency_type: str = None,
    ) -> dict:
        """
        Associate a system with a release. Required before creating builds that
        reference both the release and system.

        system: system name or UUID.
        dependency_type: SystemRoleDependencyType name or UUID.
        """
        body: dict = {"systemId": resolve_system(system)}
        dep_id = resolve_lookup("SystemRoleDependencyType", dependency_type)
        if dep_id:
            body["dependencyTypeId"] = dep_id
        return api_post(f"/releases/{release_id}/systems", body)

    @mcp.tool()
    def get_release_phases(release_id: str) -> list[dict]:
        """
        Return all phases on a release. Each phase has an id used when booking
        environments in TEBRs (book_tebr_environment phase parameter).
        """
        data = api_get(f"/releases/{release_id}/phases")
        return unwrap(data)
