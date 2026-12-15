"""Tiny JSON-lines IPC over a Unix socket in $XDG_RUNTIME_DIR."""
import json, os, socket, threading

SOCK = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "privacy-display.sock")


def request(msg: dict, timeout=2.0) -> dict:
    s = socket.socket(socket.AF_UNIX); s.settimeout(timeout)
    try:
        s.connect(SOCK)
        s.sendall((json.dumps(msg) + "\n").encode())
        return json.loads(s.makefile().readline() or "{}")
    finally:
        s.close()


class Server(threading.Thread):
    def __init__(self, handler):
        super().__init__(daemon=True)
        self.handler = handler
        try: os.unlink(SOCK)
        except FileNotFoundError: pass
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.bind(SOCK); os.chmod(SOCK, 0o600); self.sock.listen(8)

    def run(self):
        while True:
            try: c, _ = self.sock.accept()
            except OSError: return
            try:
                msg = json.loads(c.makefile().readline())
                out = self.handler(msg)
            except Exception as e:
                out = {"ok": False, "error": str(e)}
            try: c.sendall((json.dumps(out) + "\n").encode())
            finally: c.close()

    def close(self):
        self.sock.close()
        try: os.unlink(SOCK)
        except FileNotFoundError: pass
