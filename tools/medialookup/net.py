"""HTTP helper. Error messages never contain the URL (it may hold an API key)."""
import json
import time
import urllib.error
import urllib.parse
import urllib.request


class NetError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def request_json(url, params=None, data=None, headers=None, timeout=30, retries=2):
    host = urllib.parse.urlparse(url).netloc
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    body = json.dumps(data).encode() if data is not None else None
    hdrs = {"Accept": "application/json", "User-Agent": "medialookup/1.0"}
    if body:
        hdrs["Content-Type"] = "application/json"
    hdrs.update(headers or {})
    last = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, body, hdrs)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < retries:
                time.sleep(min(int(e.headers.get("Retry-After") or 2), 70) + 1)
                continue
            raise NetError(f"HTTP {e.code} from {host}", e.code) from None
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            last = e
            if attempt < retries:
                time.sleep(1.5)
    raise NetError(f"Network error talking to {host}: {type(last).__name__}")
