"""The only places a phone alert may be sent to.

A subscription's address comes from whoever calls the API. Without this check the server could
be made to send requests to any address it can reach, such as other machines on the home network.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

_HOSTS = ("fcm.googleapis.com", "updates.push.services.mozilla.com")
_UNDER = (".push.apple.com", ".push.services.mozilla.com", ".notify.windows.com")

#: The whole address, in plain characters only. Python's parser and the one that sends the request
#: disagree on odd ones: "[::1%.push.apple.com]" ends like Apple's but is this computer.
_PLAIN = re.compile(r"https://[a-z0-9-]+(\.[a-z0-9-]+)+(:443)?/[A-Za-z0-9._~:/?&=%+,;@!$'()*-]*")


def is_push_service(address: str) -> bool:
    """Whether this is an https address at Google's, Apple's, Mozilla's or Microsoft's push service."""
    if not _PLAIN.fullmatch(address):
        return False
    host = urlsplit(address).hostname or ""
    return host in _HOSTS or host.endswith(_UNDER)
