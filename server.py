"""
Plutora MCP Server — stdio transport (no permanently running process).

Claude Code launches this as a subprocess on demand; it authenticates once,
keeps the bearer token in memory, and exposes Plutora operations as MCP tools.

Registration in ~/.claude/settings.json (after `pip install .`):
  {
    "mcpServers": {
      "plutora": {
        "command": "plutora-mcp"
      }
    }
  }

Or, if running from a local venv:
  {
    "mcpServers": {
      "plutora": {
        "command": "<repo>/.venv/bin/python",
        "args": ["<repo>/server.py"]
      }
    }
  }

Credentials are read from the first credentials.cfg found in:
  1. <repo>/credentials.cfg
  2. ~/.plutora/credentials.cfg

Or set PLUTORA_* environment variables in the mcpServers "env" block.
"""

from mcp.server.fastmcp import FastMCP
from tools import lookups, systems, environments, env_groups, releases, changes, builds, tecrs, tebrs, bookings, activities, criteria

mcp = FastMCP(
    "plutora",
    instructions=(
        "Plutora release management API.\n\n"

        "LOOKUPS — always resolve names to UUIDs before creating/updating:\n"
        "  get_lookup_values() for type/status/priority enums.\n"
        "  get_users() for user IDs. get_organizations() for org IDs.\n\n"

        "FILTER SYNTAX (query-string filters on all search_* tools):\n"
        "  Wrap every field name and every value in backticks: `fieldName` = `value`\n"
        "  Operators: = != ~ (contains) !~ (not contains) > >= < <= HasValue HasNoValue IsWithin\n"
        "  Logic: AND OR — AND takes precedence. Filters are case-insensitive.\n"
        "  Multiple expressions MUST each be wrapped in parentheses:\n"
        "    ( `name` ~ `ABC` ) or ( `displayColor` ~ `#00` )\n"
        "  Date formats: YYYY-MM-DD or YYYY/MM/DD or MM/DD/YYYY or DD-MM-YYYY\n"
        "  IsWithin — comma-separated list, NO spaces after commas:\n"
        "    `name` IsWithin `Value1,Value2,Value3`\n\n"

        "PAGINATION — all search_* tools accept pageNum (0-based) and recordsPerPage (max 100, default 100).\n\n"

        "CRITERIA/ACTIVITIES — setting status=Completed requires actual_completed_date (ISO 8601).\n\n"

        "POST /filter endpoints (Releases, Changes, TECRs, TEBRs) accept a JSON body with\n"
        "  ExpandoObject for complex nested filters and searchFilters for sorting."
    ),
)

for module in [lookups, systems, environments, env_groups, releases, changes, builds, tecrs, tebrs, bookings, activities, criteria]:
    module.register(mcp)


def main() -> None:
    """Console-script entry point — used by the `plutora-mcp` command."""
    mcp.run()  # Uses stdio transport by default — no port, no daemon needed


if __name__ == "__main__":
    main()
