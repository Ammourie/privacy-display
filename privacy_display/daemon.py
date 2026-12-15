"""Privacy daemon: owns state, spawns the overlay, serves IPC. No GUI toolkit."""
import dataclasses, os, signal, subprocess, sys, threading, time
from . import config as cfgmod, ipc
from .privacy.state import PrivacyState
from .camera.monitor import WebcamMonitor
from .window_manager.watcher import WindowWatcher


class Daemon:
    def __init__(self, boot=False):
        self.boot = boot
        self.boot_locked = False   # login lock: only the system password (or `privacyctl unlock`) ends it
        self.cfg = cfgmod.load()
        self.state = PrivacyState()
        self.lock = threading.RLock()
        self.overlay = None
        self.locked = False
        self.guard_paused_until = 0.0
        self.stop = threading.Event()
        self.extras = {}   # status providers from other modules (camera, window watcher)
        self.config_hooks = []
        self.webcam = WebcamMonitor(self)
        self.extras["webcam"] = self.webcam.status
        self.config_hooks.append(self.webcam.apply_config)
        self.watcher = WindowWatcher(self)
        self.extras["window"] = self.watcher.status
        self.config_hooks.append(self.watcher.refresh)

    # ---- overlay process management
    def _ensure_overlay(self):
        if self.overlay and self.overlay.poll() is None:
            return
        root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        env = dict(os.environ, PYTHONPATH=root + os.pathsep + os.environ.get("PYTHONPATH", ""))
        self.overlay = subprocess.Popen(           # works from any cwd (autostart runs in $HOME)
            [sys.executable, "-m", "privacy_display.privacy.overlay"],
            stdin=subprocess.PIPE, text=True, bufsize=1, cwd=root, env=env)
        self._send("set %s %s" % (self.cfg.opacity, self.cfg.pattern))

    def _face_hint(self):
        from .detection.recognizer import Recognizer
        return "face" if self.cfg.guard_enabled and Recognizer.load() is not None else "-"

    def face_unlock(self):
        """Enrolled owner seen alone by the camera: end any lock (used for the login lock too)."""
        if self.locked or self.boot_locked:
            self.unlock(pause=False)

    def _send(self, line):
        try:
            self.overlay.stdin.write(line + "\n"); self.overlay.stdin.flush()
        except (BrokenPipeError, ValueError, AttributeError):
            self.overlay = None

    def apply(self):
        with self.lock:
            if self.boot_locked:
                self._ensure_overlay()
                self._send("lock 0 - %s" % self._face_hint())   # no timeout, no bypass combo
            elif self.locked:
                self._ensure_overlay()
                self._send("lock %d %s %s" % (self.cfg.lockdown_max_minutes * 60, self.cfg.unlock_combo, self._face_hint()))
            elif self.state.active:
                self._ensure_overlay()
                self._send("set %s %s" % (self.cfg.opacity, self.cfg.pattern))
                self._send("show")
            elif self.overlay and self.overlay.poll() is None:
                self._send("unlock")
                self._send("hide")

    # ---- API for other modules (camera / app rules)
    def set_source(self, name, on):
        with self.lock:
            self.state.set_source(name, on)
        self.apply()

    def set_locked(self, on):
        with self.lock:
            if on and (time.monotonic() < self.guard_paused_until or not self.cfg.guard_enabled):
                on = False
            if on == self.locked: return
            self.locked = on
        self.apply()

    def unlock(self, pause=True, keep_boot=False):
        with self.lock:
            self.locked = False
            if not keep_boot: self.boot_locked = False
            if pause: self.guard_paused_until = time.monotonic() + self.cfg.guard_pause_minutes * 60
        self.apply()

    def set_excluded(self, on):
        with self.lock:
            self.state.excluded = on
        self.apply()

    # ---- IPC
    def status(self):
        s = {"ok": True, "active": self.state.active or self.locked or self.boot_locked, "locked": self.locked or self.boot_locked, "mode": self.state.mode,
             "manual": self.state.manual, "config": dataclasses.asdict(self.cfg)}
        for k, fn in self.extras.items():
            s[k] = fn()
        return s

    def handle(self, m):
        c = m.get("cmd")
        with self.lock:
            if c == "on": self.state.manual = True; self.state.panic = False
            elif c == "off": self.state.manual = False
            elif c == "toggle":
                self.state.panic = False
                self.state.manual = not self.state.active
                if not self.state.manual: self.state.sources.clear()
            elif c == "panic":
                self.state.panic = True; self.state.manual = False; self.unlock(keep_boot=True)
            elif c == "set":
                for k, v in m.get("values", {}).items():
                    if hasattr(self.cfg, k): setattr(self.cfg, k, v)
                from .detection.recognizer import Recognizer
                if self.cfg.guard_enabled and Recognizer.load() is None:
                    self.cfg.guard_enabled = False   # cannot guard without an enrolled owner
                if not self.cfg.guard_enabled: self.unlock(pause=False, keep_boot=True)
                self.cfg.sanitize(); cfgmod.save(self.cfg)
                self.on_config_changed()
            elif c == "unlock": self.unlock()
            elif c == "enroll": self.webcam.enroll(m.get("name") or "Owner", m.get("append", False))
            elif c == "verify": self.webcam.start_verify()
            elif c == "cancel": self.webcam.cancel()
            elif c == "preview":
                import base64
                return {"ok": True, "jpeg": base64.b64encode(self.webcam.preview).decode(), "webcam": self.webcam.status()}
            elif c == "forget":
                from .detection.recognizer import Recognizer
                Recognizer.forget(m.get("name"))
                if Recognizer.load() is None: self.cfg.guard_enabled = False
                cfgmod.save(self.cfg); self.unlock(pause=False, keep_boot=True)
            elif c == "quit": self.stop.set()
            elif c != "status": return {"ok": False, "error": "unknown command"}
        self.apply()
        return self.status()

    def on_config_changed(self):
        for fn in getattr(self, "config_hooks", []): fn(self.cfg)

    def run(self):
        for sig in (signal.SIGTERM, signal.SIGINT): signal.signal(sig, lambda *_: self.stop.set())
        srv = ipc.Server(self.handle); srv.start()
        if self.boot and self.cfg.lock_on_start:
            with self.lock: self.boot_locked = True
            self.apply()
        self.webcam.apply_config(self.cfg)
        self.watcher.start()
        try:
            while not self.stop.wait(1.0):
                # crash recovery for the overlay: if it died while active, respawn
                if (self.state.active or self.locked or self.boot_locked) and (not self.overlay or self.overlay.poll() is not None):
                    self.apply()
        finally:
            if self.overlay and self.overlay.poll() is None:
                self._send("quit")
                try: self.overlay.wait(1)
                except subprocess.TimeoutExpired: self.overlay.kill()
            self.webcam.stop_ev.set()
            srv.close()


def main():
    try:
        ipc.request({"cmd": "status"}, timeout=0.5)
        return 0                      # single instance: a daemon is already answering
    except Exception:
        pass
    Daemon(boot="--boot" in sys.argv).run()


if __name__ == "__main__":
    main()
