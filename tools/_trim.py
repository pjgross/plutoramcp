"""
Entity projections for search results.

Search endpoints can return 100+ records, each with 30+ fields including
`additionalInformation` arrays and nested relationships. That blows Claude's
context window. Each `search_*` tool accepts `full: bool = False` — when False,
results are passed through the matching projection here.

Projections are intentionally conservative: always keep ids + the one or two
fields humans use to identify the record (name, identifier, title, status).
Drop arrays and nested objects.
"""

from typing import Iterable


_SYSTEM_KEYS = (
    "id", "name", "status", "vendor", "description", "organizationId",
    "parentIds", "isSubSystem",
)

_ENVIRONMENT_KEYS = (
    "id", "name", "status", "linkedSystemId", "linkedSystemName",
    "environmentStatusId", "environmentGroupId", "isSharedEnvironment",
    "color", "url",
)

_ENV_GROUP_KEYS = ("id", "name", "description", "color", "organizationId")

_RELEASE_KEYS = (
    "id", "identifier", "name", "releaseStatusTypeId",
    "implementationDate", "organizationId", "summary",
)

_CHANGE_KEYS = (
    "id", "name", "description", "changeTypeId", "changeStatusId",
    "changePriorityId", "changeDeliveryRiskId", "assignedToId",
    "raisedById", "organizationId", "businessValueScore",
)

_BUILD_KEYS = (
    "id", "buildNumber", "buildStatus", "buildTag", "systemId",
    "releaseId", "branchName", "commitNumber", "createdDate",
)

_TECR_KEYS = (
    "id", "title", "description", "projectID", "userID",
    "crTypeID", "crStatusID", "startDate", "dueDate",
)

_TEBR_KEYS = (
    "id", "title", "description", "statusID", "typeID",
    "assignedToID", "requestorID", "releaseID", "startDate", "endDate",
)

_BOOKING_KEYS = (
    "id", "environmentId", "releaseId", "phaseId", "tebrId",
    "startDate", "endDate", "status", "state", "isEnvironmentGroup",
)

_HOST_KEYS = ("id", "name", "environmentID")

_ACTIVITY_KEYS = (
    "id", "identifier", "title", "status", "type",
    "assignedToID", "assignedWorkItemID",
    "startDate", "endDate", "forecastDate", "actualCompletedDate",
)

_CRITERIA_KEYS = _ACTIVITY_KEYS  # identical schema


def _project(record: dict, keys: Iterable[str]) -> dict:
    """Return a dict with only the allowlisted keys that are present."""
    return {k: record[k] for k in keys if k in record}


def _apply(records: list[dict], keys: tuple[str, ...], full: bool) -> list[dict]:
    if full:
        return records
    return [_project(r, keys) for r in records]


def systems(records: list[dict], full: bool = False) -> list[dict]:
    return _apply(records, _SYSTEM_KEYS, full)


def environments(records: list[dict], full: bool = False) -> list[dict]:
    return _apply(records, _ENVIRONMENT_KEYS, full)


def env_groups(records: list[dict], full: bool = False) -> list[dict]:
    return _apply(records, _ENV_GROUP_KEYS, full)


def releases(records: list[dict], full: bool = False) -> list[dict]:
    return _apply(records, _RELEASE_KEYS, full)


def changes(records: list[dict], full: bool = False) -> list[dict]:
    return _apply(records, _CHANGE_KEYS, full)


def builds(records: list[dict], full: bool = False) -> list[dict]:
    return _apply(records, _BUILD_KEYS, full)


def tecrs(records: list[dict], full: bool = False) -> list[dict]:
    return _apply(records, _TECR_KEYS, full)


def tebrs(records: list[dict], full: bool = False) -> list[dict]:
    return _apply(records, _TEBR_KEYS, full)


def bookings(records: list[dict], full: bool = False) -> list[dict]:
    return _apply(records, _BOOKING_KEYS, full)


def hosts(records: list[dict], full: bool = False) -> list[dict]:
    return _apply(records, _HOST_KEYS, full)


def activities(records: list[dict], full: bool = False) -> list[dict]:
    return _apply(records, _ACTIVITY_KEYS, full)


def criteria(records: list[dict], full: bool = False) -> list[dict]:
    return _apply(records, _CRITERIA_KEYS, full)
