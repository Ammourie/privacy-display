"""Event-driven active-window watcher (X11 PropertyNotify on root): zero CPU while idle."""
import threading
from Xlib import X, display
from ..system import x11
from .rules import evaluate


class WindowWatcher(threading.Thread):
    def __init__(self, daemon):
        super().__init__(daemon=True)
        self.d = daemon
        self.current = None

    def status(self):
        return {"window": list(self.current) if self.current else None}

    def refresh(self, *_):
        self.current = x11.active_window_class()
        on, excl = evaluate(self.d.cfg.app_rules, self.current)
        self.d.set_source("app", on)
        self.d.set_excluded(excl)

    def run(self):
        try:
            dpy = display.Display()
            root = dpy.screen().root
            root.change_attributes(event_mask=X.PropertyChangeMask)
            atom = dpy.intern_atom("_NET_ACTIVE_WINDOW")
            self.refresh()
            while True:
                ev = dpy.next_event()
                if ev.type == X.PropertyNotify and ev.atom == atom:
                    self.refresh()
        except Exception:
            pass  # no X (e.g. Wayland): app rules silently unavailable; status shows window=None
