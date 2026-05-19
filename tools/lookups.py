"""
Lookup tools — resolve human-readable names to Plutora UUIDs.

Results are cached in-process for PLUTORA_CACHE_TTL seconds (default 600).
Most create/update tools now accept names directly and resolve internally,
so callers usually don't need these except to inspect available values.
"""

from mcp.server.fastmcp import FastMCP

from plutora_client import api_get, cache_clear, cached, unwrap

LOOKUP_TYPES = [
    "EnvironmentStatus", "UsedForWorkItem", "ChangeType", "ChangeStatus",
    "ChangePriority", "ChangeDeliveryRisk", "ChangeTheme",
    "SystemRoleDependencyType", "ChangeRequestType", "ChangeRequestStatus",
    "BookingRequestStatus", "BookingRequestType", "StackLayer",
    "DeploymentPlanType", "StakeholderRole", "DeploymentPlanStatus",
    "ReleaseStatusType",
]

CUSTOM_FIELD_TYPES = [
    "SystemCustomField", "EnvironmentCustomField", "ChangeCustomField",
    "ReleaseCustomField", "ChangeRequestCustomField", "BookingRequestCustomField",
]


def register(mcp: FastMCP) -> None:

    @mcp.tool()
    def get_lookup_values(lookup_type: str) -> list[dict]:
        """
        Return all values for a Plutora lookup field as [{id, value}] pairs.

        Cached for PLUTORA_CACHE_TTL seconds (default 600). Most create/update
        tools accept names directly now, so you usually don't need this.

        lookup_type must be one of:
          EnvironmentStatus, UsedForWorkItem, ChangeType, ChangeStatus,
          ChangePriority, ChangeDeliveryRisk, ChangeTheme,
          SystemRoleDependencyType, ChangeRequestType, ChangeRequestStatus,
          BookingRequestStatus, BookingRequestType, StackLayer,
          DeploymentPlanType, StakeholderRole, DeploymentPlanStatus,
          ReleaseStatusType
        """
        return cached(
            f"lookup:{lookup_type}",
            lambda: unwrap(api_get(f"/lookupfields/{lookup_type}")),
        )

    @mcp.tool()
    def get_custom_fields(entity_type: str) -> list[dict]:
        """
        Return all custom field definitions for a Plutora entity type.

        Returns [{id, value, dataType}] where 'value' is the display name
        and 'id' is used in additionalInformation arrays. Cached.

        entity_type must be one of:
          SystemCustomField, EnvironmentCustomField, ChangeCustomField,
          ReleaseCustomField, ChangeRequestCustomField, BookingRequestCustomField
        """
        return cached(
            f"customfields:{entity_type}",
            lambda: unwrap(api_get(f"/customfields/{entity_type}")),
        )

    @mcp.tool()
    def get_users() -> list[dict]:
        """
        Return all Plutora users as [{id, userName, firstName, lastName, ...}].
        Cached. Use the id when setting assignedToId, raisedById, userID, etc.
        """
        return cached("users", lambda: unwrap(api_get("/users")))

    @mcp.tool()
    def get_organizations() -> list[dict]:
        """
        Return all Plutora organizations as [{id, name, ...}]. Cached.
        """
        return cached("organizations", lambda: unwrap(api_get("/organizations")))

    @mcp.tool()
    def get_release_templates() -> list[dict]:
        """
        Return all release templates as [{id, name, ...}]. Cached.
        """
        return cached("release_templates", lambda: unwrap(api_get("/releaseTemplates")))

    @mcp.tool()
    def get_work_item_names() -> list[dict]:
        """
        Return all phase/work-item names as [{id, name, ...}]. Cached.
        """
        return cached("work_item_names", lambda: unwrap(api_get("/workitemnames/phases")))

    @mcp.tool()
    def refresh_lookup_cache() -> dict:
        """
        Drop every cached lookup/user/org/system/release value.
        Call this after you've created a new system, user, or lookup entry
        through the Plutora UI and want subsequent resolvers to see it.
        """
        cache_clear()
        return {"cleared": True}
