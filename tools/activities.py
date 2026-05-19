"""
Release activity tools — CRUD for activities on a release.

Activities represent work items on a release plan: milestones, stage gates,
entry/exit criteria, decision points, or plain tasks. Each activity is scoped
to a release and optionally assigned to a user and a release phase.

Endpoint base: /releases/{release_id}/activities

Status values (string, not UUID): NotStarted | InProgress | Completed | NA
Type values   (string, not UUID): Activity | Milestone | StageGate |
                                   DecisionPoint | EntryCriteria | ExitCriteria
Dependency    (string, not UUID): None | Enterprise | Dependent |
                                   EnterpriseandDependent
"""

from mcp.server.fastmcp import FastMCP
from plutora_client import api_get, api_post, api_put, api_delete, unwrap
from tools import _trim
from tools._resolve import build_custom_fields_payload, resolve_phase, resolve_user


def register(mcp: FastMCP) -> None:

    @mcp.tool()
    def search_release_activities(
        release_id: str,
        full: bool = False,
    ) -> list[dict]:
        """
        List all activities on a release.

        release_id: UUID of the release.
        full:       Return complete records (default: slim projection).

        Slim projection keeps: id, identifier, title, status, type,
        assignedToID, assignedWorkItemID, startDate, endDate,
        forecastDate, actualCompletedDate.
        """
        records = unwrap(api_get(f"/releases/{release_id}/activities"))
        return _trim.activities(records, full)

    @mcp.tool()
    def get_release_activity(release_id: str, activity_id: str) -> dict:
        """
        Get a single activity by UUID.

        release_id:  UUID of the release.
        activity_id: UUID of the activity.
        """
        return api_get(f"/releases/{release_id}/activities/{activity_id}")

    @mcp.tool()
    def create_release_activity(
        release_id: str,
        title: str,
        identifier: str = None,
        description: str = None,
        status: str = None,
        type: str = None,
        activity_dependency_type: str = None,
        assigned_to: str = None,
        assigned_work_item_id: str = None,
        start_date: str = None,
        end_date: str = None,
        forecast_date: str = None,
        actual_completed_date: str = None,
    ) -> dict:
        """
        Create an activity on a release.

        release_id:   UUID of the release (required).
        title:        Activity title (required).
        identifier:   Short code / label (optional).
        description:  Free-text description.
        status:       NotStarted (default) | InProgress | Completed | NA
        type:         Activity (default) | Milestone | StageGate |
                      DecisionPoint | EntryCriteria | ExitCriteria
        activity_dependency_type:
                      None | Enterprise | Dependent | EnterpriseandDependent
        assigned_to:  User name, email, or UUID.
        assigned_work_item_id:
                      Phase name or UUID to associate this activity with.
        start_date / end_date / forecast_date / actual_completed_date:
                      ISO 8601 datetime strings.
        """
        body: dict = {"title": title}
        if identifier is not None:
            body["identifier"] = identifier
        if description is not None:
            body["description"] = description
        if status is not None:
            body["status"] = status
        if type is not None:
            body["type"] = type
        if activity_dependency_type is not None:
            body["activityDependencyType"] = activity_dependency_type
        assigned_to_id = resolve_user(assigned_to)
        if assigned_to_id is not None:
            body["assignedToID"] = assigned_to_id
        phase_id = resolve_phase(release_id, assigned_work_item_id)
        if phase_id is not None:
            body["assignedWorkItemID"] = phase_id
        if start_date is not None:
            body["startDate"] = start_date
        if end_date is not None:
            body["endDate"] = end_date
        if forecast_date is not None:
            body["forecastDate"] = forecast_date
        if actual_completed_date is not None:
            body["actualCompletedDate"] = actual_completed_date
        return api_post(f"/releases/{release_id}/activities", body)

    @mcp.tool()
    def update_release_activity(
        release_id: str,
        activity_id: str,
        title: str = None,
        identifier: str = None,
        description: str = None,
        status: str = None,
        type: str = None,
        activity_dependency_type: str = None,
        assigned_to: str = None,
        assigned_work_item_id: str = None,
        start_date: str = None,
        end_date: str = None,
        forecast_date: str = None,
        actual_completed_date: str = None,
    ) -> dict:
        """
        Update an activity (GET + merge + PUT).

        release_id:  UUID of the release.
        activity_id: UUID of the activity.

        Only supplied (non-None) fields are changed; everything else is
        preserved from the existing record.

        status:  NotStarted | InProgress | Completed | NA
        type:    Activity | Milestone | StageGate | DecisionPoint |
                 EntryCriteria | ExitCriteria
        activity_dependency_type:
                 None | Enterprise | Dependent | EnterpriseandDependent
        assigned_to: User name, email, or UUID.
        assigned_work_item_id: Phase name or UUID.
        """
        existing = api_get(f"/releases/{release_id}/activities/{activity_id}")

        updates: dict = {}
        if title is not None:
            updates["title"] = title
        if identifier is not None:
            updates["identifier"] = identifier
        if description is not None:
            updates["description"] = description
        if status is not None:
            updates["status"] = status
        if type is not None:
            updates["type"] = type
        if activity_dependency_type is not None:
            updates["activityDependencyType"] = activity_dependency_type
        assigned_to_id = resolve_user(assigned_to)
        if assigned_to_id is not None:
            updates["assignedToID"] = assigned_to_id
        phase_id = resolve_phase(release_id, assigned_work_item_id)
        if phase_id is not None:
            updates["assignedWorkItemID"] = phase_id
        if start_date is not None:
            updates["startDate"] = start_date
        if end_date is not None:
            updates["endDate"] = end_date
        if forecast_date is not None:
            updates["forecastDate"] = forecast_date
        if actual_completed_date is not None:
            updates["actualCompletedDate"] = actual_completed_date

        merged = {**existing, **updates}
        return api_put(f"/releases/{release_id}/activities/{activity_id}", merged)

    @mcp.tool()
    def delete_release_activity(release_id: str, activity_id: str) -> None:
        """
        Delete an activity from a release.

        release_id:  UUID of the release.
        activity_id: UUID of the activity.
        """
        api_delete(f"/releases/{release_id}/activities/{activity_id}")

    @mcp.tool()
    def set_activity_custom_fields(
        release_id: str,
        activity_id: str,
        fields: dict,
    ) -> dict:
        """
        Set custom field values on a release activity.

        release_id:  UUID of the release.
        activity_id: UUID of the activity.
        fields:      Dict of {field_name: value}. Field names are resolved
                     against the ReleaseCustomField definitions; values are
                     stored as free text.

        Example:
            set_activity_custom_fields(
                release_id="...",
                activity_id="...",
                fields={"Approver": "jane.doe@example.com", "Priority": "High"},
            )
        """
        payload = build_custom_fields_payload("ReleaseCustomField", fields)
        return api_put(
            f"/releases/{release_id}/activities/{activity_id}/additionalInformation",
            payload,
        )
