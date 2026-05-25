"""Minimal Model Context Protocol (MCP) server in Python.

Exposes two tools over stdio:
  - get_time(timezone): current datetime in the given IANA timezone (defaults to UTC)
  - text_stats(text):  character / word / line counts for an input string
"""

from __future__ import annotations

import json
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("mcp-server-python")


@mcp.tool()
def get_time(timezone: str = "UTC") -> str:
    """Return the current date and time in the requested IANA timezone.

    Args:
        timezone: IANA timezone name, e.g. "America/New_York". Defaults to UTC.

    Returns:
        JSON string with the timezone and ISO-formatted datetime.
    """
    try:
        tz = ZoneInfo(timezone)
    except ZoneInfoNotFoundError:
        return json.dumps({"error": f"Unknown timezone: {timezone}"})

    return json.dumps(
        {
            "timezone": timezone,
            "datetime": datetime.now(tz).isoformat(timespec="seconds"),
        }
    )


@mcp.tool()
def text_stats(text: str) -> str:
    """Return character / word / line counts for an input string.

    Args:
        text: The text to analyze.

    Returns:
        JSON string with chars, words, and lines counts.
    """
    chars = len(text)
    stripped = text.strip()
    words = 0 if not stripped else len(stripped.split())
    lines = 0 if text == "" else len(text.splitlines() or [""])
    return json.dumps({"chars": chars, "words": words, "lines": lines})


if __name__ == "__main__":
    mcp.run()
