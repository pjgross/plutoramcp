"""
Build tools — CRUD for Plutora builds and job execution records.

Name-aware parameters: system and release accept names/identifiers.

Important API quirks:
  - build_status must be uppercase: "SUCCESSFUL" or "FAILED"
  - Job executions endpoint uses capital B: /Builds/{id}/JobExecutions
  - Job executions body is a JSON array (not a single object)
  - jobType is always "None"
"""

from mcp.server.fastmcp import FastMCP

from plutora_client import api_get, api_get_all, api_post, unwrap

from ._resolve import resolve_release, resolve_system
from . import _trim


def register(mcp: FastMCP) -> None:

    @mcp.tool()
    def search_builds(
        filter: str = None,
        system: str = None,
        full: bool = False,
    ) -> list[dict]:
        """
        Search Plutora builds. Returns a slim projection by default; pass
        full=True for the complete record.

        filter: OData-style filter, e.g. `buildTag` = `CRM_2026_R01`
        system: System name or UUID — filters server-side when provided.
        Leave both empty to return all builds.
        """
        params: dict = {}
        if filter:
            params["filter"] = filter
        system_id = resolve_system(system)
        if system_id:
            params["systemId"] = system_id
        return _trim.builds(api_get_all("/builds", params=params or None), full)

    @mcp.tool()
    def get_build(build_id: str) -> dict:
        """
        Get a single build by UUID.
        """
        return api_get(f"/builds/{build_id}")

    @mcp.tool()
    def create_build(
        system: str,
        build_number: str,
        build_status: str,
        release: str = None,
        build_tag: str = "",
        branch: str = "",
        commit_number: str = "",
    ) -> dict:
        """
        Create a new build record. Returns the created object with its id.

        system:       (Sub)system name or UUID.
        build_number: Build number string, e.g. "5".
        build_status: Must be uppercase: "SUCCESSFUL" or "FAILED".
        release:      Release identifier/name or UUID (optional).
        build_tag:    Tag string, typically the release identifier.
        branch:       Source branch name.
        commit_number: Commit hash or identifier.
        """
        body: dict = {
            "systemId": resolve_system(system),
            "buildNumber": build_number,
            "buildStatus": build_status.upper(),
            "buildTag": build_tag,
            "branchName": branch,
            "commitNumber": commit_number,
        }
        release_id = resolve_release(release)
        if release_id:
            body["releaseId"] = release_id
        return api_post("/builds", body)

    @mcp.tool()
    def add_build_job_execution(
        build_id: str,
        job_name: str,
        status: str,
        application: str = "",
        reference: str = "",
        start_time: str = "",
        end_time: str = "",
    ) -> dict:
        """
        Add a job execution record to a build.

        build_id:   UUID of the build.
        job_name:   Job name, e.g. "Unit Tests", "Deploy to SIT".
        status:     Execution status, e.g. "Success", "Failed".
        application: Application name tag.
        reference:  Reference string (e.g. release identifier).
        start_time: ISO 8601 start time, e.g. "2026-01-07T06:18:00".
        end_time:   ISO 8601 end time.

        NOTE: Endpoint is POST /Builds/{id}/JobExecutions (capital B).
        Body is sent as a JSON array.
        """
        entry: dict = {
            "jobName": job_name,
            "status": status,
            "jobType": "None",
            "application": application,
            "reference": reference,
        }
        if start_time:
            entry["startTime"] = start_time
        if end_time:
            entry["endTime"] = end_time
        return api_post(f"/Builds/{build_id}/JobExecutions", [entry])
