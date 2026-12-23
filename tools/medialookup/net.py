"""HTTP helper. Error messages never contain the URL (it may hold an API key)."""
import json
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_TIMEOUT = 15
QUICK = {"on": False}  # connection tests: short timeout, no retries
HINT = " Check your internet; if the site is blocked, use a VPN or set HTTPS_PROXY."


class NetError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def _reason(e):
    """Short human description of a connection failure (never includes the URL)."""
    r = getattr(e, "reason", e)
    if isinstance(r, socket.gaierror):
        return "DNS lookup failed", True
    if isinstance(r, (TimeoutError, socket.timeout)):
        return "timed out", True
    if isinstance(r, ConnectionRefusedError):
        return "connection refused", True
    if isinstance(r, ConnectionResetError):
        return "connection reset", False
    if isinstance(r, ssl.SSLError):
        return "TLS/SSL error", False
    if isinstance(r, json.JSONDecodeError):
        return "response was not JSON", False
    return type(r).__name__, False


def request_json(url, params=None, data=None, headers=None, timeout=None, retries=2):
    host = urllib.parse.urlparse(url).netloc
    if QUICK["on"]:
        timeout, retries = 8, 0
    timeout = timeout or DEFAULT_TIMEOUT
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    body = json.dumps(data).encode() if data is not None else None
    hdrs = {"Accept": "application/json", "User-Agent": "medialookup/1.0"}
    if body:
        hdrs["Content-Type"] = "application/json"
    hdrs.update(headers or {})
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, body, hdrs)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            if (e.code == 429 or e.code >= 500) and attempt < retries:
                wait = int(e.headers.get("Retry-After") or 2) if e.code == 429 else 2
                time.sleep(min(wait, 70) + 1)
                continue
            hint = {401: " (the API key was rejected)", 403: " (access denied: key or region)",
                    404: " (not found)"}.get(e.code, "")
            raise NetError(f"HTTP {e.code} from {host}{hint}", e.code) from None
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as e:
            reason, permanent = _reason(e)
            if attempt < retries and not permanent:
                time.sleep(1.5)
                continue
            extra = HINT if permanent else ""
            raise NetError(f"{host}: {reason}.{extra}") from None
