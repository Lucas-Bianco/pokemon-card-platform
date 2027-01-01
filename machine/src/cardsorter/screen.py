"""The page on the machine's own touchscreen.

It is served by the machine itself, so it works when the card app does not. Only this computer can open
it: whoever presses Resume has to be standing at the machine.
"""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files

from cardsorter.machine import Machine, Refused

PORT = 8020


def serve(machine: Machine, port: int = PORT) -> ThreadingHTTPServer:
    here = files("cardsorter")
    pages = {
        "/": (here.joinpath("screen.html").read_bytes(), "text/html; charset=utf-8"),
        "/archivo.woff2": (here.joinpath("archivo.woff2").read_bytes(), "font/woff2"),
    }
    presses = {
        "/start": lambda b: machine.start(int(b["setup"]), str(b["kind"])),
        "/resume": lambda b: machine.resume(),
        "/pause": lambda b: machine.pause(),
        "/stop": lambda b: machine.stop(),
        "/end": lambda b: machine.end(),
        "/bin": lambda b: machine.bin(int(b["number"]), b["emptied"] is True),
        "/emptied": lambda b: machine.all_emptied(),
        "/teach": lambda b: machine.teach(str(b["what"]), str(b.get("kind", "raw"))),
        "/teach/done": lambda b: machine.teach_done(b["keep"] is True),
        "/teach/forget": lambda b: machine.forget_back(str(b["back"])),
        "/refilled": lambda b: machine.refilled(int(b["feeder"]) - 1),
    }

    class Handler(BaseHTTPRequestHandler):
        def _say(self, status: int, body: object, kind: str = "application/json") -> None:
            raw = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _from_here(self) -> bool:
            """Not a page from the internet that found its way to this address."""
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
            return host in ("localhost", "127.0.0.1")

        def do_GET(self) -> None:
            if not self._from_here():
                return self._say(403, {"error": "Only on the machine itself."})
            if self.path in pages:
                return self._say(200, *pages[self.path])
            if self.path == "/status":
                return self._say(200, machine.status())
            if self.path == "/setups":
                try:
                    return self._say(200, machine.setups())
                except Refused as no:
                    return self._say(409, {"error": str(no)})
            # /picture/new/0 or /picture/back/<its name>. The page adds ?something for a fresh one.
            parts = self.path.partition("?")[0].split("/")
            if len(parts) == 4 and parts[1] == "picture" and (found := machine.picture(parts[2], parts[3])):
                return self._say(200, found, "image/jpeg")
            self._say(404, {"error": "No such page."})

        def do_POST(self) -> None:
            # Another website can't add this header without being asked, and it isn't answered.
            if not self._from_here() or self.headers.get("X-Sorter") != "1":
                return self._say(403, {"error": "Only on the machine itself."})
            press = presses.get(self.path)
            if press is None:
                return self._say(404, {"error": "No such button."})
            try:
                size = min(int(self.headers.get("Content-Length") or 0), 10_000)
                body = json.loads(self.rfile.read(size) or b"{}")
                press(body)
                self._say(200, machine.status())
            except Refused as no:
                self._say(409, {"error": str(no)})
            except (ValueError, KeyError, TypeError):
                self._say(400, {"error": "That didn't make sense."})

        def log_message(self, *args) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    return server
