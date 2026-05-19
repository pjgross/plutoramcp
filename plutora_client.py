"""
Plutora API client — config loading, OAuth2 authentication, HTTP helpers.

Token is cached for the lifetime of the process (refreshed on 401).
Config is read from the first credentials.cfg found in the search path,
with individual values overridable by PLUTORA_* environment variables.
"""

import json
import os
import time
from typing import Any, Callable

import requests

# ---------------------------------------------------------------------------
# Config loading
# ---------------------------------------------------------------------------

_CFG_SEARCH_PATHS = [
    os.path.join(os.path.dirname(__file__), "credentials.cfg"),
    os.path.expanduser("~/.plutora/credentials.cfg"),
]


def _load_config() -> dict:
    for path in _CFG_SEARCH_PATHS:
        if os.path.exists(path):
            with open(path) as f:
                return json.load(f)
    return {}


_cfg = _load_config()


def _cfg_get(env_name: str, *cfg_keys: str, default: str = "") -> str:
    """Read from env var first, then nested config keys, then default."""
    value = os.environ.get(env_name)
    if value:
        return value
    node = _cfg
    for key in cfg_keys:
        if isinstance(node, dict):
            node = node.get(key, {})
        else:
            node = {}
    return node if isinstance(node, str) else default


AUTH_URL = _cfg_get("PLUTORA_AUTH_URL", "urls", "authUrl") or "https://ukoauth.plutora.com/"
BASE_URL = _cfg_get("PLUTORA_BASE_URL", "urls", "baseUrl") or "https://ukapi.plutora.com/"

_CLIENT_ID = _cfg_get("PLUTORA_CLIENT_ID", "credentials", "client_id")
_CLIENT_SECRET = _cfg_get("PLUTORA_CLIENT_SECRET", "credentials", "client_secret")
_USERNAME = _cfg_get("PLUTORA_USERNAME", "credentials", "username")
_PASSWORD = _cfg_get("PLUTORA_PASSWORD", "credentials", "password")

# Defaults exposed for use by tool modules
DEFAULT_ORG = _cfg_get("PLUTORA_DEFAULT_ORGANIZATION", "defaults", "organization")
DEFAULT_USER = _cfg_get("PLUTORA_DEFAULT_USER", "defaults", "User")

# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------

_token: str | None = None


def _authenticate() -> str:
    url = AUTH_URL.rstrip("/") + "/oauth/token"
    headers = {
        "content-type": "application/x-www-form-urlencoded",
        "cache-control": "no-cache",
    }
    payload = (
        f"client_id={_CLIENT_ID}&"
        f"client_secret={_CLIENT_SECRET}&"
        f"grant_type=password&"
        f"username={_USERNAME.replace('@', '%40')}&"
        f"password={_PASSWORD}"
    )
    resp = requests.post(url, data=payload, headers=headers)
    resp.raise_for_status()
    return resp.json()["access_token"]


def get_token() -> str:
    global _token
    if _token is None:
        _token = _authenticate()
    return _token


def _invalidate_token() -> None:
    global _token
    _token = None


# ---------------------------------------------------------------------------
# HTTP helpers
# ---------------------------------------------------------------------------

def _headers() -> dict:
    return {
        "accept": "application/json",
        "Content-Type": "application/json",
        "Plutora-Info": "script.name=mcp_server",
        "Authorization": f"bearer {get_token()}",
    }


def _url(path: str) -> str:
    return BASE_URL.rstrip("/") + "/" + path.lstrip("/")


def api_get(path: str, params: dict = None):
    """GET request. Returns parsed JSON (list or dict)."""
    resp = requests.get(_url(path), headers=_headers(), params=params)
    if resp.status_code == 401:
        _invalidate_token()
        resp = requests.get(_url(path), headers=_headers(), params=params)
    resp.raise_for_status()
    return resp.json()


def api_get_all(path: str, params: dict = None) -> list:
    """GET request with automatic pagination. Fetches all pages and returns a flat list.

    Plutora paginates via pageNum (0-based) / totalCount fields in the response.
    Falls back gracefully for endpoints that return a bare list.
    """
    params = dict(params or {})
    params["pageNum"] = 0
    all_items: list = []
    while True:
        data = api_get(path, params=params)
        if isinstance(data, list):
            return data  # Non-paginated endpoint
        result_set = data.get("resultSet") or data.get("items") or []
        all_items.extend(result_set)
        total = data.get("totalCount", len(all_items))
        if len(all_items) >= total or not result_set:
            break
        params["pageNum"] += 1
    return all_items


def api_post(path: str, body) -> dict:
    """POST request. Returns parsed JSON dict."""
    resp = requests.post(_url(path), headers=_headers(), json=body)
    if resp.status_code == 401:
        _invalidate_token()
        resp = requests.post(_url(path), headers=_headers(), json=body)
    if not resp.ok:
        raise _build_error("POST", path, resp)
    return resp.json() if resp.text else {}


def api_put(path: str, body) -> dict:
    """PUT request. body may be a list (e.g. additionalInformation). Returns parsed JSON."""
    resp = requests.put(_url(path), headers=_headers(), json=body)
    if resp.status_code == 401:
        _invalidate_token()
        resp = requests.put(_url(path), headers=_headers(), json=body)
    if not resp.ok:
        raise _build_error("PUT", path, resp)
    return resp.json() if resp.text else {}


def api_post_form(path: str, fields: dict) -> dict:
    """POST request with multipart/form-data body (e.g. /environmentHealthCheck).
    Returns parsed JSON. Does not set Content-Type — requests sets it automatically."""
    def _make_files():
        return {k: (None, str(v)) for k, v in fields.items()}

    headers = {
        "accept": "application/json",
        "Plutora-Info": "script.name=mcp_server",
        "Authorization": f"bearer {get_token()}",
    }
    resp = requests.post(_url(path), headers=headers, files=_make_files())
    if resp.status_code == 401:
        _invalidate_token()
        headers["Authorization"] = f"bearer {get_token()}"
        resp = requests.post(_url(path), headers=headers, files=_make_files())
    if not resp.ok:
        raise _build_error("POST", path, resp)
    return resp.json() if resp.text else {}


def api_delete(path: str) -> None:
    """DELETE request."""
    resp = requests.delete(_url(path), headers=_headers())
    if resp.status_code == 401:
        _invalidate_token()
        resp = requests.delete(_url(path), headers=_headers())
    if not resp.ok:
        raise _build_error("DELETE", path, resp)


# ---------------------------------------------------------------------------
# Response normalisation
# ---------------------------------------------------------------------------

def unwrap(data) -> list:
    """
    Normalise Plutora's inconsistent response shapes into a plain list.
    - bare list             → returned as-is
    - {"resultSet": [...]}  → the inner list
    - {"items": [...]}      → the inner list
    - single dict           → [data]
    """
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        if "resultSet" in data:
            return data["resultSet"]
        if "items" in data:
            return data["items"]
        return [data]
    return []


# ---------------------------------------------------------------------------
# TTL cache — reduces round-trips for near-static lookup data
# ---------------------------------------------------------------------------

_CACHE_TTL_SECONDS = int(os.environ.get("PLUTORA_CACHE_TTL", "600"))
_cache: dict[str, tuple[float, Any]] = {}


def cached(key: str, loader: Callable[[], Any], ttl: int | None = None) -> Any:
    """Return a cached value, computing it via loader() on miss or expiry.

    TTL defaults to PLUTORA_CACHE_TTL (env var) or 600 seconds. Pass ttl=0 to
    bypass the cache (refresh immediately).
    """
    effective_ttl = _CACHE_TTL_SECONDS if ttl is None else ttl
    now = time.time()
    if effective_ttl > 0:
        entry = _cache.get(key)
        if entry is not None and now - entry[0] < effective_ttl:
            return entry[1]
    value = loader()
    _cache[key] = (now, value)
    return value


def cache_clear() -> None:
    """Drop every cached entry — call after a mutation that invalidates lookups."""
    _cache.clear()


# ---------------------------------------------------------------------------
# Structured error formatting — extract Plutora's error body + add hints
# ---------------------------------------------------------------------------

_LOOKUP_HINTS = [
    ("changetype", 'get_lookup_values("ChangeType")'),
    ("changestatus", 'get_lookup_values("ChangeStatus")'),
    ("changepriority", 'get_lookup_values("ChangePriority")'),
    ("changedeliveryrisk", 'get_lookup_values("ChangeDeliveryRisk")'),
    ("changetheme", 'get_lookup_values("ChangeTheme")'),
    ("environmentstatus", 'get_lookup_values("EnvironmentStatus")'),
    ("usedforworkitem", 'get_lookup_values("UsedForWorkItem")'),
    ("usageworkitem", 'get_lookup_values("UsedForWorkItem")'),
    ("changerequesttype", 'get_lookup_values("ChangeRequestType")'),
    ("changerequeststatus", 'get_lookup_values("ChangeRequestStatus")'),
    ("crtype", 'get_lookup_values("ChangeRequestType")'),
    ("crstatus", 'get_lookup_values("ChangeRequestStatus")'),
    ("bookingrequeststatus", 'get_lookup_values("BookingRequestStatus")'),
    ("bookingrequesttype", 'get_lookup_values("BookingRequestType")'),
    ("releasestatustype", 'get_lookup_values("ReleaseStatusType")'),
    ("userid", "get_users()"),
    ("assignedto", "get_users()"),
    ("raisedby", "get_users()"),
    ("requestorid", "get_users()"),
    ("organizationid", "get_organizations()"),
    ("templateid", "get_release_templates()"),
    ("linkedsystemid", "search_systems()"),
    ("systemid", "search_systems()"),
    ("releaseid", "search_releases()"),
    ("projectid", "search_releases()"),
    ("environmentid", "search_environments()"),
    ("phaseid", "get_release_phases(release_id)"),
]


def _extract_plutora_message(body_text: str) -> str:
    """Pull the human-readable message out of Plutora's error JSON, falling back
    to the raw text trimmed to 300 chars."""
    if not body_text:
        return ""
    try:
        data = json.loads(body_text)
    except (ValueError, TypeError):
        return body_text[:300]
    if isinstance(data, dict):
        # Plutora variants: {"message": ...}, {"Message": ...}, {"errors": [...]}
        for key in ("message", "Message", "error_description", "error"):
            if key in data and isinstance(data[key], str):
                return data[key]
        if "errors" in data and isinstance(data["errors"], list):
            parts = [str(e) for e in data["errors"] if e]
            if parts:
                return "; ".join(parts)
        if "modelState" in data and isinstance(data["modelState"], dict):
            parts = [
                f"{k}: {', '.join(v)}" if isinstance(v, list) else f"{k}: {v}"
                for k, v in data["modelState"].items()
            ]
            if parts:
                return "; ".join(parts)
    return body_text[:300]


def _hint_for(text: str) -> str:
    """Suggest the relevant lookup tool when the error mentions a known ID field."""
    lowered = text.lower()
    for needle, tool in _LOOKUP_HINTS:
        if needle in lowered:
            return f" Hint: call {tool} to resolve the expected value."
    return ""


def _build_error(verb: str, path: str, resp) -> RuntimeError:
    message = _extract_plutora_message(resp.text or "")
    hint = _hint_for(message or path)
    summary = f"{verb} {path} failed ({resp.status_code})"
    if message:
        summary += f": {message}"
    if hint:
        summary += hint
    return RuntimeError(summary)


# ---------------------------------------------------------------------------
# Startup config validation — fail fast with a clear message
# ---------------------------------------------------------------------------

def cfg_section(section: str) -> dict:
    """Return a sub-section of the loaded config as a dict, or {} if absent."""
    return dict(_cfg.get(section, {}))


def _validate_config() -> None:
    missing = [
        label
        for label, value in [
            ("client_id / PLUTORA_CLIENT_ID", _CLIENT_ID),
            ("client_secret / PLUTORA_CLIENT_SECRET", _CLIENT_SECRET),
            ("username / PLUTORA_USERNAME", _USERNAME),
            ("password / PLUTORA_PASSWORD", _PASSWORD),
        ]
        if not value
    ]
    if missing:
        raise RuntimeError(
            "Plutora credentials missing: "
            + ", ".join(missing)
            + ". Create credentials.cfg (see credentials.cfg.example) in the repo "
            + "root or ~/.plutora/, or set PLUTORA_* environment variables."
        )


_validate_config()
