"""The Smart PI's door for other programs on this PC: the `pi` command in a terminal and the VS Code panel.

A small HTTP server on 127.0.0.1 only, with a random token written in the person's data folder
(bridge.json): a program reads it to talk to the open PI. Endpoints (JSON, header
`Authorization: Bearer <token>`):
- POST /pedido   {"texto": ..., "pasta": optional project}  -> the request goes to the Smart PI
- GET  /eventos  Server-Sent Events: what the Smart PI does, as it happens
- POST /parar, POST /desfazer, GET /estado
Browsers are refused before the token is even looked at: a request with an Origin header (sent by every
page's fetch) or a Host other than this address (a site's DNS rebinding) gets 403.
"""

import json
import logging
import queue
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from pidreams.core import paths

log = logging.getLogger(__name__)

# What the clients see: the Smart PI's work and the reply.
EVENTS = {"user", "agent_start", "agent_chunk", "agent_end", "smart_plan", "smart_activity", "smart_card",
          "smart_notice", "file_written", "code_output", "code_result", "smart_open", "smart_close"}
PING_S = 15


def info_file() -> Path:
    return paths.smart_dir() / "bridge.json"


class Bridge:
    def __init__(self, submit, stop, undo, state):
        """submit(text, folder | None) -> None or the reason it was refused; stop(); undo() -> bool;
        state() -> dict. Called from the server's threads."""
        self._submit, self._stop, self._undo, self._state = submit, stop, undo, state
        self._token = secrets.token_hex(24)
        self._clients: list[queue.Queue] = []
        self._lock = threading.Lock()
        self._server: ThreadingHTTPServer | None = None

    def start(self) -> int:
        bridge = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):          # the app's log, not stderr
                pass

            def _authorized(self) -> bool:
                port = self.server.server_address[1]
                if "Origin" in self.headers or self.headers.get("Host") not in (f"127.0.0.1:{port}",
                                                                                f"localhost:{port}"):
                    self._json(403, {"erro": "só programas deste computador, não páginas da web"})
                    return False
                if secrets.compare_digest(self.headers.get("Authorization", ""), f"Bearer {bridge._token}"):
                    return True
                self._json(401, {"erro": "token inválido"})
                return False

            def _json(self, status: int, body: dict) -> None:
                data = json.dumps(body, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _body(self) -> dict:
                try:
                    length = int(self.headers.get("Content-Length") or 0)
                    return json.loads(self.rfile.read(length) or b"{}")
                except (ValueError, OSError):
                    return {}

            def do_GET(self):
                if not self._authorized():
                    return
                if self.path == "/estado":
                    self._json(200, bridge._state())
                elif self.path == "/eventos":
                    bridge._stream(self)
                else:
                    self._json(404, {"erro": "não existe"})

            def do_OPTIONS(self):                 # a browser's preflight: never allowed
                self._json(403, {"erro": "só programas deste computador, não páginas da web"})

            def do_POST(self):
                if not self._authorized():
                    return
                body = self._body()
                if self.path == "/pedido":
                    text = str(body.get("texto", "")).strip()
                    if not text:
                        self._json(400, {"erro": "pedido vazio"})
                        return
                    refused = bridge._submit(text, body.get("pasta") or None)
                    self._json(409 if refused else 200, {"erro": refused} if refused else {"ok": True})
                elif self.path == "/parar":
                    bridge._stop()
                    self._json(200, {"ok": True})
                elif self.path == "/desfazer":
                    self._json(200, {"ok": bool(bridge._undo())})
                else:
                    self._json(404, {"erro": "não existe"})

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        port = self._server.server_address[1]
        threading.Thread(target=self._server.serve_forever, daemon=True, name="smart-bridge").start()
        info_file().parent.mkdir(parents=True, exist_ok=True)
        info_file().write_text(json.dumps({"porta": port, "token": self._token}), encoding="utf-8")
        log.info("[Smart] bridge on 127.0.0.1:%d", port)
        return port

    def stop(self) -> None:
        if self._server:
            self._server.shutdown()
            info_file().unlink(missing_ok=True)
        with self._lock:
            for client in self._clients:
                client.put(None)

    def publish(self, etype: str, data) -> None:
        if etype not in EVENTS:
            return
        with self._lock:
            for client in self._clients:
                client.put((etype, data))

    def _stream(self, handler: BaseHTTPRequestHandler) -> None:
        client: queue.Queue = queue.Queue()
        with self._lock:
            self._clients.append(client)
        try:
            handler.send_response(200)
            handler.send_header("Content-Type", "text/event-stream; charset=utf-8")
            handler.send_header("Cache-Control", "no-cache")
            handler.end_headers()
            handler.wfile.write(b": conectado\n\n")
            handler.wfile.flush()
            while True:
                try:
                    item = client.get(timeout=PING_S)
                except queue.Empty:
                    handler.wfile.write(b": ping\n\n")          # notices a client that went away
                    handler.wfile.flush()
                    continue
                if item is None:
                    return
                etype, data = item
                payload = json.dumps(data, ensure_ascii=False, default=str)
                handler.wfile.write(f"event: {etype}\ndata: {payload}\n\n".encode("utf-8"))
                handler.wfile.flush()
        except OSError:
            pass                                   # the terminal or VS Code closed the connection
        finally:
            with self._lock:
                self._clients.remove(client)
