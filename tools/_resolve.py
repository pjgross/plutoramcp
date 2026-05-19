"""
Name → UUID resolvers, backed by the plutora_client.cached() TTL cache.

Every resolver accepts a string that is either a UUID (returned as-is) or a
human-readable name/identifier/email. If a name cannot be found, it raises
a RuntimeError listing the available candidates so Claude can self-correct.

All resolvers are defensive: they pass through None and empty strings, so tool
functions can call them unconditionally on optional parameters.
"""

import re
from typing import Callable

from plutora_client import api_get, api_get_all, cached, unwrap

_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.IGNORECASE,
)


def _is_uuid(value: str) -> bool:
    return bool(_UUID_RE.match(value))


def _find(
    records: list[dict],
    needle: str,
    keys: tuple[str, ...],
) -> dict | None:
    """Case-insensitive exact match on any of the given keys."""
    target = needle.strip().lower()
    for record in records:
        for key in keys:
            val = record.get(key)
            if isinstance(val, str) and val.strip().lower() == target:
                return record
    return None


def _samples(records: list[dict], keys: tuple[str, ...], limit: int = 10) -> list[str]:
    names: list[str] = []
    for record in records:
        for key in keys:
            val = record.get(key)
            if isinstance(val, str) and val:
                names.append(val)
                break
        if len(names) >= limit:
            break
    return names


def _load_lookup(lookup_type: str) -> list[dict]:
    return cached(
        f"lookup:{lookup_type}",
        lambda: unwrap(api_get(f"/lookupfields/{lookup_type}")),
    )


def _load_users() -> list[dict]:
    return cached("users", lambda: unwrap(api_get("/users")))


def _load_organizations() -> list[dict]:
    return cached("organizations", lambda: unwrap(api_get("/organizations")))


def _load_release_templates() -> list[dict]:
    return cached("release_templates", lambda: unwrap(api_get("/releaseTemplates")))


def _load_custom_fields(entity_type: str) -> list[dict]:
    return cached(
        f"customfields:{entity_type}",
        lambda: unwrap(api_get(f"/customfields/{entity_type}")),
    )


def _load_systems() -> list[dict]:
    return cached("systems", lambda: unwrap(api_get("/systems")))


def _load_releases() -> list[dict]:
    return cached("releases", lambda: unwrap(api_get("/releases")))


def _load_environments() -> list[dict]:
    return cached("environments", lambda: unwrap(api_get("/environments")))


def _load_env_groups() -> list[dict]:
    return cached("env_groups", lambda: unwrap(api_get("/environmentGroups")))


def _load_work_item_names() -> list[dict]:
    return cached("work_item_names", lambda: unwrap(api_get("/workitemnames/phases")))


def _resolve(
    value: str | None,
    loader: Callable[[], list[dict]],
    keys: tuple[str, ...],
    entity: str,
) -> str | None:
    if value is None or value == "":
        return value
    if _is_uuid(value):
        return value
    records = loader()
    match = _find(records, value, keys)
    if match is None:
        samples = _samples(records, keys)
        raise RuntimeError(
            f"{entity} not found: {value!r}. "
            f"Available ({min(len(records), 10)} of {len(records)}): {samples}"
        )
    return match["id"]


# Public resolvers --------------------------------------------------------

def resolve_lookup(lookup_type: str, value: str | None) -> str | None:
    return _resolve(
        value,
        lambda: _load_lookup(lookup_type),
        ("value", "name"),
        f"{lookup_type} lookup",
    )


def resolve_user(value: str | None) -> str | None:
    return _resolve(
        value,
        _load_users,
        ("userName", "emailAddress", "fullName", "displayName"),
        "user",
    )


def resolve_organization(value: str | None) -> str | None:
    return _resolve(value, _load_organizations, ("name",), "organization")


def resolve_release_template(value: str | None) -> str | None:
    return _resolve(value, _load_release_templates, ("name",), "release template")


def resolve_system(value: str | None) -> str | None:
    return _resolve(value, _load_systems, ("name",), "system")


def resolve_systems(values: list[str] | None) -> list[str] | None:
    if values is None:
        return None
    return [resolve_system(v) for v in values]


def resolve_release(value: str | None) -> str | None:
    return _resolve(value, _load_releases, ("identifier", "name"), "release")


def resolve_environment(value: str | None) -> str | None:
    return _resolve(value, _load_environments, ("name",), "environment")


def resolve_env_group(value: str | None) -> str | None:
    return _resolve(value, _load_env_groups, ("name",), "environment group")


def resolve_phase(release_id: str, value: str | None) -> str | None:
    if value is None or value == "":
        return value
    if _is_uuid(value):
        return value
    phases = cached(
        f"release_phases:{release_id}",
        lambda: unwrap(api_get(f"/releases/{release_id}/phases")),
    )
    match = _find(phases, value, ("name", "phaseName"))
    if match is None:
        samples = _samples(phases, ("name", "phaseName"))
        raise RuntimeError(
            f"phase not found on release {release_id}: {value!r}. Available: {samples}"
        )
    return match["id"]


def resolve_criterion(release_id: str, value: str | None) -> str | None:
    if value is None or value == "":
        return value
    if _is_uuid(value):
        return value
    criteria = cached(
        f"release_criteria:{release_id}",
        lambda: unwrap(api_get(f"/releases/{release_id}/criterias")),
    )
    match = _find(criteria, value, ("identifier", "title"))
    if match is None:
        samples = _samples(criteria, ("identifier", "title"))
        raise RuntimeError(
            f"criterion not found on release {release_id}: {value!r}. "
            f"Available: {samples}"
        )
    return match["id"]


def resolve_activity(release_id: str, value: str | None) -> str | None:
    if value is None or value == "":
        return value
    if _is_uuid(value):
        return value
    acts = cached(
        f"release_activities:{release_id}",
        lambda: unwrap(api_get(f"/releases/{release_id}/activities")),
    )
    match = _find(acts, value, ("identifier", "title"))
    if match is None:
        samples = _samples(acts, ("identifier", "title"))
        raise RuntimeError(
            f"activity not found on release {release_id}: {value!r}. "
            f"Available: {samples}"
        )
    return match["id"]


# Custom fields -----------------------------------------------------------

_CUSTOM_FIELD_TYPE_MAP = {
    "SystemCustomField": "System",
    "EnvironmentCustomField": "Environment",
    "ChangeCustomField": "Change",
    "ReleaseCustomField": "Release",
    "ChangeRequestCustomField": "ChangeRequest",
    "BookingRequestCustomField": "BookingRequest",
}


def build_custom_fields_payload(
    entity_custom_field_type: str,
    fields: dict | list,
) -> list[dict]:
    """Convert a user-friendly {name: value} dict into the full Plutora payload.

    If `fields` is already a list of fully-formed dicts, it is returned unchanged
    (backwards compatible with callers that build the payload themselves).
    """
    if isinstance(fields, list):
        return fields
    if not isinstance(fields, dict):
        raise TypeError(
            "fields must be a dict of {name: value} or a list of pre-built entries"
        )

    definitions = _load_custom_fields(entity_custom_field_type)
    by_name = {d.get("value", "").strip().lower(): d for d in definitions}

    entity_kind = _CUSTOM_FIELD_TYPE_MAP.get(entity_custom_field_type, entity_custom_field_type)
    payload: list[dict] = []
    for name, value in fields.items():
        defn = by_name.get(name.strip().lower())
        if defn is None:
            available = [d.get("value") for d in definitions if d.get("value")]
            raise RuntimeError(
                f"custom field {name!r} not found on {entity_custom_field_type}. "
                f"Available: {available}"
            )
        entry = {
            "id": defn["id"],
            "name": defn.get("value", name),
            "type": entity_kind,
            "dataType": defn.get("dataType", "FreeText"),
            "text": "" if value is None else str(value),
        }
        payload.append(entry)
    return payload
