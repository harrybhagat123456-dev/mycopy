"""
VJ-LinkProtector Bot — URL Shortener Module
Integrates with Droplink (or similar) URL shortener APIs.
"""
import logging

import requests

from bot import SHORTNER_URL, SHORTNER_API

logger = logging.getLogger(__name__)


async def shorten_url(long_url: str) -> str:
    """
    Convert a long URL to a shortened URL using the configured shortener API.
    Returns the shortened URL on success, or empty string on failure.
    This function is async-compatible (can be awaited) but uses synchronous
    requests internally (safe for Pyrogram's thread pool).
    """
    if not SHORTNER_API or not SHORTNER_URL:
        return ""

    try:
        # Standard Droplink / Ouo / similar API format
        api_url = f"{SHORTNER_URL}?api={SHORTNER_API}&url={long_url}"
        response = requests.get(api_url, timeout=10)
        data = response.json()

        if data.get("status") == "success" and data.get("shortenedUrl"):
            return data["shortenedUrl"]

        # Some APIs use different response keys
        if response.status_code == 200 and data.get("shortenedUrl"):
            return data["shortenedUrl"]

        logger.warning("Shortener API returned: %s", data)
        return ""

    except requests.Timeout:
        logger.warning("URL shortener request timed out.")
        return ""
    except requests.RequestException as e:
        logger.error("URL shortener request error: %s", e)
        return ""
    except (ValueError, KeyError) as e:
        logger.error("URL shortener response parse error: %s", e)
        return ""
