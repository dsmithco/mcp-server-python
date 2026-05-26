"""Minimal Model Context Protocol (MCP) server in Python.

Exposes four tools over stdio:
  - get_time(timezone):               current datetime in the given IANA timezone
  - text_stats(text):                 character / word / line counts
  - get_weather(location, day):       forecast via Open-Meteo (no API key)
  - get_movies_in_theaters(...):      now-playing via TMDB (requires TMDB_API_KEY)
"""

from __future__ import annotations

import json
import os
from datetime import date as date_cls, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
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


@mcp.tool()
def get_weather(location: str, day: str | None = None) -> str:
    """Return the forecast for a location on a given day.

    Uses Open-Meteo (no API key required). Day defaults to today.

    Args:
        location: Place name, e.g. "San Francisco" or "Tokyo, Japan".
        day: ISO date YYYY-MM-DD. Defaults to today in the location's timezone.

    Returns:
        JSON string with location, date, high_c, low_c, precipitation_mm.
    """
    try:
        with httpx.Client(timeout=15.0) as client:
            geocode = client.get(
                "https://geocoding-api.open-meteo.com/v1/search",
                params={"name": location, "count": 1, "format": "json"},
            )
            geocode.raise_for_status()
            results = geocode.json().get("results") or []
            if not results:
                return json.dumps({"error": f"Location not found: {location}"})
            place = results[0]

            target_date = day or date_cls.today().isoformat()

            forecast = client.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude": place["latitude"],
                    "longitude": place["longitude"],
                    "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,weather_code",
                    "timezone": "auto",
                    "start_date": target_date,
                    "end_date": target_date,
                },
            )
            forecast.raise_for_status()
            daily = forecast.json().get("daily") or {}
            if not daily.get("temperature_2m_max"):
                return json.dumps({"error": f"No forecast for {target_date} at {location}"})

            full_name = ", ".join(
                p for p in [place.get("name"), place.get("admin1"), place.get("country")] if p
            )
            return json.dumps(
                {
                    "location": full_name,
                    "latitude": place["latitude"],
                    "longitude": place["longitude"],
                    "date": target_date,
                    "high_c": daily["temperature_2m_max"][0],
                    "low_c": (daily.get("temperature_2m_min") or [None])[0],
                    "precipitation_mm": (daily.get("precipitation_sum") or [0])[0],
                    "weather_code": (daily.get("weather_code") or [None])[0],
                }
            )
    except httpx.HTTPError as exc:
        return json.dumps({"error": f"Weather lookup failed: {exc}"})


@mcp.tool()
def get_movies_in_theaters(
    region: str = "US",
    rating: str | None = None,
    limit: int = 10,
) -> str:
    """Return movies currently in theaters in a country, optionally filtered by rating.

    Uses TMDB. Requires TMDB_API_KEY env var (free signup at themoviedb.org).

    Args:
        region: ISO 3166-1 alpha-2 country code (e.g. "US", "GB", "CA"). Defaults to US.
        rating: MPAA-style certification filter (e.g. "PG-13"). Defaults to no filter.
        limit: Max results, 1-20. Defaults to 10.

    Returns:
        JSON string with region, filter_rating, and a list of movie results.
    """
    api_key = os.environ.get("TMDB_API_KEY")
    if not api_key:
        return json.dumps(
            {"error": "TMDB_API_KEY is not set. Free signup at themoviedb.org."}
        )

    country = region.upper()
    cap = max(1, min(int(limit), 20))
    today = date_cls.today()
    six_weeks_ago = today - timedelta(days=42)

    params = {
        "with_release_type": "3",
        "region": country,
        "sort_by": "popularity.desc",
        "primary_release_date.gte": six_weeks_ago.isoformat(),
        "primary_release_date.lte": today.isoformat(),
    }
    if rating:
        params["certification_country"] = country
        params["certification"] = rating

    try:
        with httpx.Client(timeout=15.0) as client:
            res = client.get(
                "https://api.themoviedb.org/3/discover/movie",
                params=params,
                headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"},
            )
            res.raise_for_status()
            data = res.json()
            movies = [
                {
                    "title": m.get("title"),
                    "release_date": m.get("release_date"),
                    "rating": rating,
                    "vote_average": m.get("vote_average"),
                    "overview": m.get("overview"),
                }
                for m in (data.get("results") or [])[:cap]
            ]
            return json.dumps({"region": country, "filter_rating": rating, "results": movies})
    except httpx.HTTPError as exc:
        return json.dumps({"error": f"Movie lookup failed: {exc}"})


if __name__ == "__main__":
    mcp.run()
