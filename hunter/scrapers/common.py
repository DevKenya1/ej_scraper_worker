import re
import time

import requests
from django.conf import settings


def http_get(url, **kwargs):
    """GET with an honest User-Agent, a timeout and one gentle retry."""
    headers = {"User-Agent": settings.USER_AGENT, "Accept": "application/json, text/xml, */*"}
    headers.update(kwargs.pop("headers", {}))
    last = None
    for attempt in range(2):
        try:
            r = requests.get(url, headers=headers, timeout=60, **kwargs)
            r.raise_for_status()
            return r
        except requests.RequestException as exc:  # noqa: PERF203
            last = exc
            time.sleep(3)
    raise last


def normalize_ke_phone(raw: str) -> str:
    """Return 2547XXXXXXXX / 2541XXXXXXXX, or '' if it does not look like a Kenyan number."""
    if not raw:
        return ""
    first = re.split(r"[;,/]", raw)[0]
    digits = re.sub(r"\D", "", first)
    if digits.startswith("0") and len(digits) == 10:
        digits = "254" + digits[1:]
    elif len(digits) == 9 and digits[0] in "17":
        digits = "254" + digits
    # Mobile numbers only (07xx / 01xx). Landlines like 020... cannot receive WhatsApp.
    if len(digits) == 12 and digits.startswith(("2547", "2541")):
        return digits
    return ""
