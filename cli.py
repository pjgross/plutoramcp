#!/usr/bin/env python3
"""
Plutora CLI — invoke any Plutora tool from the command line.

Usage:
    cli.py <tool_name> [json_kwargs]
    cli.py list

    tool_name:   Name of the tool function (e.g. search_systems, get_release)
    json_kwargs: Optional JSON object of keyword arguments

Examples:
    cli.py search_systems
    cli.py search_systems '{"filter": "`name` = `CRM`"}'
    cli.py get_system '{"system_id": "abc123-..."}'
    cli.py search_releases '{"filter": "`implementationDate` >= `2026-01-01`"}'
    cli.py get_lookup_values '{"lookup_type": "EnvironmentStatus"}'
    cli.py list
"""

import json
import sys
import os

# Ensure the mcp directory is on sys.path regardless of working directory
_BASE = os.path.dirname(os.path.abspath(__file__))
if _BASE not in sys.path:
    sys.path.insert(0, _BASE)

from tools import lookups, systems, environments, env_groups, releases, changes, builds, tecrs, tebrs, bookings, activities, criteria


class _ToolRegistry:
    """Minimal FastMCP stand-in that collects tool functions by name."""

    def __init__(self):
        self._tools: dict = {}

    def tool(self):
        def decorator(fn):
            self._tools[fn.__name__] = fn
            return fn
        return decorator


def _build_registry() -> _ToolRegistry:
    registry = _ToolRegistry()
    for module in [lookups, systems, environments, env_groups, releases, changes, builds, tecrs, tebrs, bookings, activities, criteria]:
        module.register(registry)
    return registry


def main() -> None:
    registry = _build_registry()

    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help", "help"):
        print(__doc__)
        print("Available tools:")
        for name in sorted(registry._tools):
            print(f"  {name}")
        return

    tool_name = sys.argv[1]

    if tool_name == "list":
        for name in sorted(registry._tools):
            print(name)
        return

    kwargs = {}
    if len(sys.argv) > 2:
        try:
            kwargs = json.loads(sys.argv[2])
        except json.JSONDecodeError as e:
            print(f"Error: invalid JSON args: {e}", file=sys.stderr)
            sys.exit(1)

    if tool_name not in registry._tools:
        print(f"Error: unknown tool '{tool_name}'", file=sys.stderr)
        print("Run 'cli.py list' to see all available tools.", file=sys.stderr)
        sys.exit(1)

    try:
        result = registry._tools[tool_name](**kwargs)
        print(json.dumps(result, indent=2, default=str))
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
