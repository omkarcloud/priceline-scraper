"""Configuration for the Priceline Scraper. Everything can be set with an environment
variable; the defaults work out of the box.

    PORT              port the API listens on (default 8000)
    PRICELINE_PROXY   proxy URL for every request, e.g. http://user:pass@host:port
                      (default: none, requests go out from your own connection).
                      Priceline sits behind PerimeterX, which answers a home or
                      office connection but refuses cloud servers (AWS, Google
                      Cloud, Azure): on a server, set a datacenter proxy here.
                      On your own computer, leave it unset.
    CACHE             0 fetches anew on every call (default 1: an answer is kept in memory for
                      a while)

Everything else below is a plain constant with a working default.
"""
import os

PORT = int(os.environ.get("PORT", "8000"))

PRICELINE_PROXY = os.environ.get("PRICELINE_PROXY") or None


# ---- what the code reads off config: defaults for a direct run ----
CACHE_ENABLED = os.environ.get("CACHE", "1").lower() not in ("0", "false", "no", "off")   # answers kept in memory for a while (cache.py)
MAX_RETRIES = 3
PRICELINE_EXIT = PRICELINE_PROXY      # the exit every session leaves through: your proxy, or direct
RETRY_BACKOFF = 2
