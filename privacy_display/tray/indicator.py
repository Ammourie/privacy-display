"""System tray (GTK3 + AyatanaAppIndicator3). Separate process: GTK3 and GTK4 cannot share one."""
import subprocess
import gi
gi.require_version("Gtk", "3.0"); gi.require_version("AyatanaAppIndicator3", "0.1")
from gi.repository import Gtk, GLib, AyatanaAppIndicator3 as AI
from .. import ipc
from ..system import launcher


def call(msg):
    try: return ipc.request(msg, timeout=1.0)
    except Exception: return None


class Tray:
    def __init__(self):
        self.ind = AI.Indicator.new("privacy-display", "security-low-symbolic", AI.IndicatorCategory.APPLICATION_STATUS)
        self.ind.set_status(AI.IndicatorStatus.ACTIVE)
        m = Gtk.Menu()
        self.status = Gtk.MenuItem(label="…"); self.status.set_sensitive(False); m.append(self.status)
        self.cam = Gtk.MenuItem(label="")
        self.cam.set_sensitive(False); m.append(self.cam)
        m.append(Gtk.SeparatorMenuItem())
        self.toggle = self._item(m, "Toggle privacy", lambda *_: call({"cmd": "toggle"}))
        self.webcam = self._item(m, "Webcam monitoring", self.on_webcam)
        self._item(m, "Open dashboard", lambda *_: subprocess.Popen([launcher.path("privacy-display")]))
        m.append(Gtk.SeparatorMenuItem())
        self._item(m, "Emergency disable", lambda *_: subprocess.Popen([launcher.path("privacyctl"), "panic"]))
        self._item(m, "Quit Privacy Display (force close)", self.force_quit)
        m.show_all(); self.ind.set_menu(m)
        self.cfg_webcam = False
        GLib.timeout_add_seconds(2, self.poll); self.poll()

    def _item(self, menu, label, cb):
        it = Gtk.MenuItem(label=label); it.connect("activate", cb); menu.append(it); return it

    def force_quit(self, *_):
        subprocess.run(["pkill", "-f", r"[b]in/privacy-display$"])          # dashboard window
        call({"cmd": "quit"})                                                # service + overlay + camera
        GLib.timeout_add(500, lambda: (Gtk.main_quit(), False)[1])

    def on_webcam(self, *_):
        call({"cmd": "set", "values": {"webcam_enabled": not self.cfg_webcam}})

    def poll(self):
        s = call({"cmd": "status"})
        if not s:
            self.status.set_label("Daemon not running"); self.ind.set_icon("dialog-warning-symbolic"); return True
        self.cfg_webcam = s["config"]["webcam_enabled"]
        self.status.set_label("Privacy: ON (%s)" % s["mode"] if s["active"] else "Privacy: off (%s)" % s["mode"])
        self.ind.set_icon("security-high-symbolic" if s["active"] else "security-low-symbolic")
        w = s.get("webcam", {})
        watching = w.get("state") == "watching"
        self.cam.set_label("● Webcam monitoring ACTIVE (%d face%s)" % (w["faces"], "" if w["faces"] == 1 else "s")
                           if watching else "Webcam monitoring off" if not self.cfg_webcam else "Webcam: " + w.get("state", "?"))
        self.ind.set_label("● CAM" if watching else "", "")
        return True


def main():
    Tray(); Gtk.main()

if __name__ == "__main__":
    main()
