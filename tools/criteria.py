"""
Release criteria tools — CRUD for criteria on a release.

Criteria represent entry/exit gates on a release: sign-offs, approvals,
regression test completions, etc. Each criterion is scoped to a release and
optionally assigned to a user and a release phase.

Endpoint base: /releases/{release_id}/criterias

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
    def search_release_criteria(
        release_id: str,
        full: bool = False,
    ) -> list[dict]:
        """
        List all criteria on a release.

        release_id: UUID of the release.
        full:       Return complete records (default: slim projection).

        Slim projection keeps: id, identifier, title, status, type,
        assignedToID, assignedWorkItemID, startDate, endDate,
        forecastDate, actualCompletedDate.
        """
        records = unwrap(api_get(f"/releases/{release_id}/criterias"))
        return _trim.criteria(records, full)

    @mcp.tool()
    def get_release_criterion(release_id: str, criterion_id: str) -> dict:
        """
        Get a single criterion by UUID.

        release_id:   UUID of the release.
        criterion_id: UUID of the criterion.
        """
        return api_get(f"/releases/{release_id}/criterias/{criterion_id}")

    @mcp.tool()
    def create_release_criterion(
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
        Create a criterion on a release.

        release_id:   UUID of the release (required).
        title:        Criterion title (required).
        identifier:   Short code / label (optional).
        description:  Free-text description.
        status:       NotStarted (default) | InProgress | Completed | NA
        type:         Activity | Milestone | StageGate | DecisionPoint |
                      EntryCriteria | ExitCriteria
        activity_dependency_type:
                      None | Enterprise | Dependent | EnterpriseandDependent
        assigned_to:  User name, email, or UUID.
        assigned_work_item_id:
                      Phase name or UUID to associate this criterion with.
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
        return api_post(f"/releases/{release_id}/criterias", body)

    @mcp.tool()
    def update_release_criterion(
        release_id: str,
        criterion_id: str,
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
        Update a criterion (GET + merge + PUT).

        release_id:   UUID of the release.
        criterion_id: UUID of the criterion.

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
        existing = api_get(f"/releases/{release_id}/criterias/{criterion_id}")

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
        return api_put(f"/releases/{release_id}/criterias/{criterion_id}", merged)

    @mcp.tool()
    def delete_release_criterion(release_id: str, criterion_id: str) -> None:
        """
        Delete a criterion from a release.

        release_id:   UUID of the release.
        criterion_id: UUID of the criterion.
        """
        api_delete(f"/releases/{release_id}/criterias/{criterion_id}")

    @mcp.tool()
    def set_criterion_custom_fields(
        release_id: str,
        criterion_id: str,
        fields: dict,
    ) -> dict:
        """
        Set custom field values on a release criterion.

        release_id:   UUID of the release.
        criterion_id: UUID of the criterion.
        fields:       Dict of {field_name: value}. Field names are resolved
                      against the ReleaseCustomField definitions; values are
                      stored as free text.

        Example:
            set_criterion_custom_fields(
                release_id="...",
                criterion_id="...",
                fields={"Approver": "jane.doe@example.com"},
            )
        """
        payload = build_custom_fields_payload("ReleaseCustomField", fields)
        return api_put(
            f"/releases/{release_id}/criterias/{criterion_id}/additionalInformation",
            payload,
        )
