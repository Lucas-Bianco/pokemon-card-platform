"""The only places a phone alert may be sent to.

A subscription's address comes from whoever calls the API. Without this check the server could
be made to send requests to any address it can reach, such as other machines on the home network.
"""

from __future__ import annotations

from urllib.parse import urlsplit

_HOSTS = ("fcm.googleapis.com", "updates.push.services.mozilla.com")
_UNDER = (".push.apple.com", ".push.services.mozilla.com", ".notify.windows.com")


def is_push_service(address: str) -> bool:
    """Whether this is an https address at Google's, Apple's, Mozilla's or Microsoft's push service."""
    if any(c.isspace() or c == "\\" or ord(c) < 32 for c in address):
        return False
    try:
        parts = urlsplit(address)
        port = parts.port
    except ValueError:
        return False
    if parts.scheme != "https" or port not in (None, 443) or "@" in parts.netloc:
        return False
    host = parts.hostname or ""
    return host in _HOSTS or host.endswith(_UNDER)
