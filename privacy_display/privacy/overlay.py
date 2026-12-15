"""Overlay process (GTK4/X11). Controlled over stdin; exits on EOF => never orphaned.

Commands (one per line):  show | hide | set <opacity> <pattern> | quit
"""
import os, random, sys, threading, time
import gi
gi.require_version("Gtk", "4.0"); gi.require_version("Gdk", "4.0"); gi.require_version("GdkX11", "4.0")
from gi.repository import Gtk, Gdk, GLib, GdkX11, Gio  # noqa
import cairo
from privacy_display.system import x11
from privacy_display.config import MAX_OPACITY
from privacy_display import ipc
from privacy_display.system import auth

CSS = b"""
window.pd-overlay, window.pd-overlay > * { background: transparent; }
window.pd-lock, window.pd-lock > * { background: #000; color: #8a8a8a; }
window.pd-lock .pd-clock { font-size: 96px; font-weight: 200; color: #f0f0f0; letter-spacing: 2px; }
window.pd-lock .pd-date { font-size: 17px; color: #7a7a7a; margin-bottom: 18px; }
window.pd-lock .pd-user { font-size: 15px; color: #bdbdbd; margin-top: 26px; }
window.pd-lock .pd-icon { color: #5a5a5a; margin-top: 10px; }
window.pd-lock .pd-hint { font-size: 13px; color: #6f8f7f; margin-top: 4px; }
window.pd-lock .pd-hint.pd-ok { color: #5fd08f; }
window.pd-lock button.pd-unlock { background: #161616; color: #e6e6e6; border: 1px solid #2c2c2c;
  border-radius: 999px; padding: 11px 44px; font-size: 15px; min-width: 200px; box-shadow: none; }
window.pd-lock button.pd-unlock:hover { background: #222; border-color: #444; }
window.pd-lock button.pd-unlock:disabled { color: #666; }
window.pd-lock entry.pd-pw { background: #0d0d0d; color: #f0f0f0; border: 1px solid #333;
  border-radius: 999px; padding: 9px 18px; min-width: 250px; box-shadow: none; }
window.pd-lock entry.pd-pw:focus-within { border-color: #6a8cff; }
window.pd-lock .pd-msg { color: #d06a6a; font-size: 13px; min-height: 18px; }
"""


def _noise_tile(n=128):
    data = bytearray(n * n * 4)
    for i in range(0, len(data), 4):
        a = random.randint(0, 255)
        data[i:i + 4] = bytes((0, 0, 0, a))  # premultiplied black w/ random alpha
    surf = cairo.ImageSurface.create_for_data(data, cairo.FORMAT_ARGB32, n, n)
    pat = cairo.SurfacePattern(surf); pat.set_extend(cairo.EXTEND_REPEAT)
    return pat, data


class OverlayWindow(Gtk.Window):
    def __init__(self, app, monitor, state):
        super().__init__(application=app, decorated=False, resizable=False)
        self.monitor, self.state = monitor, state
        self.add_css_class("pd-overlay")
        self.set_can_focus(False); self.set_focusable(False)
        self.area = Gtk.DrawingArea(); self.area.set_draw_func(self._draw)
        self.set_child(self.area)
        self.set_title("privacy-display-overlay")
        self.set_opacity(0.0)
        g = monitor.get_geometry()
        self.set_default_size(g.width, g.height)
        self.connect("map", self._on_map)
        self._fade_id = 0

    def _on_map(self, *_):
        GLib.idle_add(self._prep)

    def _prep(self):
        surf = self.get_surface()
        if isinstance(surf, GdkX11.X11Surface):
            xid = surf.get_xid()
            x11.make_click_through(xid)
            x11.set_overlay_state(xid)
        self.fullscreen_on_monitor(self.monitor)
        return False

    def _draw(self, area, cr, w, h):
        st = self.state
        p = st["pattern"]
        if p == "solid":
            cr.set_source_rgba(0, 0, 0, 1); cr.paint()
        elif p == "lines":
            cr.set_source_rgba(0, 0, 0, 1); cr.paint()
            cr.set_source_rgba(0.12, 0.12, 0.12, 1); cr.set_line_width(1)
            for y in range(0, h, 4):
                cr.move_to(0, y + .5); cr.line_to(w, y + .5)
            cr.stroke()
        elif p == "dots":
            cr.set_source_rgba(0, 0, 0, 0.55); cr.paint()
            cr.set_source_rgba(0, 0, 0, 1)
            for y in range(0, h, 6):
                for x in range(0, w, 6):
                    cr.rectangle(x, y, 3, 3)
            cr.fill()
        else:  # noise
            pat, self._keep = _noise_tile()
            cr.set_source(pat); cr.paint()

    def fade_to(self, target, ms=150):
        if self._fade_id:
            GLib.source_remove(self._fade_id)
        start, steps = self.get_opacity(), max(ms // 16, 1)
        n = [0]
        def tick():
            n[0] += 1
            self.set_opacity(start + (target - start) * n[0] / steps)
            if n[0] >= steps:
                self._fade_id = 0
                if target == 0:
                    self.set_visible(False)
                return False
            return True
        if target > 0:
            self.set_visible(True)
        self._fade_id = GLib.timeout_add(16, tick)


class LockWindow(Gtk.Window):
    """Opaque black, interactive lock screen: an Unlock button that asks for the login password."""

    def __init__(self, app, monitor, combo, face=False):
        super().__init__(application=app, decorated=False, resizable=False)
        self.app_, self.monitor, self.busy = app, monitor, False
        self.add_css_class("pd-lock")
        self.set_title("privacy-display-lock")
        g = monitor.get_geometry(); self.set_default_size(g.width, g.height)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8,
                      halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self.clock = Gtk.Label(); self.clock.add_css_class("pd-clock")
        self.date = Gtk.Label(); self.date.add_css_class("pd-date")
        icon = Gtk.Image.new_from_icon_name("system-lock-screen-symbolic")
        icon.set_pixel_size(28); icon.add_css_class("pd-icon")
        user = Gtk.Label(label=GLib.get_real_name() if GLib.get_real_name() not in ("", "Unknown") else GLib.get_user_name())
        user.add_css_class("pd-user")
        self.hint = Gtk.Label(label="Looking for your face…" if face else "Screen locked")
        self.hint.add_css_class("pd-hint")
        self.btn = Gtk.Button(label="Unlock with password"); self.btn.add_css_class("pd-unlock")
        self.btn.set_halign(Gtk.Align.CENTER)
        self.entry = Gtk.PasswordEntry(show_peek_icon=True); self.entry.add_css_class("pd-pw")
        self.entry.set_visible(False)
        self.msg = Gtk.Label(); self.msg.add_css_class("pd-msg")
        for w in (self.clock, self.date, icon, user, self.hint, self.btn, self.entry, self.msg):
            box.append(w)
        self.set_child(box)
        self._tick(); self._clock_id = GLib.timeout_add_seconds(1, self._tick)
        self.connect("destroy", lambda *_: GLib.source_remove(self._clock_id))
        self.btn.connect("clicked", self._on_button)
        self.entry.connect("activate", self._submit)
        self.combo = self._parse(combo)
        if self.combo:
            kc = Gtk.EventControllerKey(); kc.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
            kc.connect("key-pressed", self._on_key); self.add_controller(kc)
        self.connect("map", lambda *_: GLib.idle_add(self._prep))

    def _tick(self):
        now = GLib.DateTime.new_now_local()
        self.clock.set_label(now.format("%H:%M")); self.date.set_label(now.format("%A, %-d %B"))
        return True

    @staticmethod
    def _parse(combo):
        if not combo or combo == "-":
            return None
        parts = combo.lower().split("+")
        mods = {"ctrl": Gdk.ModifierType.CONTROL_MASK, "alt": Gdk.ModifierType.ALT_MASK,
                "shift": Gdk.ModifierType.SHIFT_MASK, "super": Gdk.ModifierType.SUPER_MASK}
        need = 0
        for m in parts[:-1]:
            need |= int(mods.get(m, 0))
        key = Gdk.keyval_from_name(parts[-1].upper() if len(parts[-1]) > 1 else parts[-1])
        return need, key

    def _on_key(self, ctrl, keyval, keycode, state):
        need, key = self.combo
        care = int(Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.ALT_MASK |
                   Gdk.ModifierType.SHIFT_MASK | Gdk.ModifierType.SUPER_MASK)
        if Gdk.keyval_to_lower(keyval) == Gdk.keyval_to_lower(key) and (int(state) & care) == need:
            self.app_.finish_lock()
            return True
        return False

    def _prep(self):
        surf = self.get_surface()
        if isinstance(surf, GdkX11.X11Surface):
            x11.set_overlay_state(surf.get_xid())
        self.fullscreen_on_monitor(self.monitor)
        self.present()
        return False

    def _on_button(self, *_):
        if not self.entry.get_visible():
            self.entry.set_visible(True); self.entry.grab_focus()
            self.btn.set_label("Confirm"); self.hint.set_visible(False)
        else:
            self._submit()

    def _submit(self, *_):
        if self.busy:
            return
        pw = self.entry.get_text()
        self.busy = True; self.btn.set_sensitive(False); self.msg.set_label("Checking…")
        def work():
            ok = auth.check_password(pw)
            GLib.idle_add(self._result, ok)
        threading.Thread(target=work, daemon=True).start()

    def _result(self, ok):
        if ok:
            self.app_.finish_lock()
            return False
        self.entry.set_text(""); self.msg.set_label("Wrong password")
        def again():
            self.busy = False; self.btn.set_sensitive(True); self.entry.grab_focus(); return False
        GLib.timeout_add(1500, again)
        return False


class OverlayApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=None, flags=Gio.ApplicationFlags.NON_UNIQUE)
        self.state = {"opacity": 0.6, "pattern": "solid", "shown": False}
        self.windows = []
        self.lock_windows = []
        self.lock_cfg = None       # (max_seconds, combo) while locked
        self._lock_timers = []

    # ---- lock screen
    def start_lock(self, secs, combo, face=False):
        if self.lock_cfg == (secs, combo, face):
            return                      # idempotent: the daemon re-sends "lock" on every refresh
        self.end_lock(rebuild=False)
        self.lock_cfg = (secs, combo, face)
        self.state["shown"] = False
        for w in self.windows:
            w.set_visible(False)
        self._build_lock_windows()
        if secs > 0:
            self._lock_timers.append(GLib.timeout_add_seconds(int(secs), self._timeout))
        self._lock_timers.append(GLib.timeout_add(700, self._keep_front))

    def _build_lock_windows(self):
        mons = Gdk.Display.get_default().get_monitors()
        for i in range(mons.get_n_items()):
            w = LockWindow(self, mons.get_item(i), self.lock_cfg[1], self.lock_cfg[2])
            self.lock_windows.append(w); w.present()

    def _keep_front(self):
        for w in self.lock_windows:
            if not w.is_active():
                w.present()
        return True

    def _timeout(self):
        self.finish_lock()
        return False

    def end_lock(self, rebuild=True):
        for t in self._lock_timers:
            GLib.source_remove(t)
        self._lock_timers = []
        for w in self.lock_windows:
            w.destroy()
        self.lock_windows = []
        was, self.lock_cfg = self.lock_cfg, None
        if was and rebuild:
            self.rebuild()

    def finish_lock(self):
        """Password accepted (or emergency combo / timeout): tell the daemon, then drop the lock."""
        self.end_lock()
        threading.Thread(target=InputNotify.unlock, daemon=True).start()

    def do_activate(self):
        prov = Gtk.CssProvider(); prov.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        mons = Gdk.Display.get_default().get_monitors()
        mons.connect("items-changed", lambda *_: self.rebuild())
        self.rebuild()
        self.hold()
        GLib.io_add_watch(sys.stdin.fileno(), GLib.IO_IN | GLib.IO_HUP, self.on_stdin)

    def rebuild(self):
        for w in self.windows + self.lock_windows:
            w.destroy()
        self.windows, self.lock_windows = [], []
        if self.lock_cfg:
            self._build_lock_windows()
            return
        mons = Gdk.Display.get_default().get_monitors()
        for i in range(mons.get_n_items()):
            win = OverlayWindow(self, mons.get_item(i), self.state)
            self.windows.append(win)
            if self.state["shown"]:
                win.present(); win.fade_to(self.state["opacity"])

    def on_stdin(self, fd, cond):
        line = sys.stdin.readline()
        if not line:
            self.end_lock(rebuild=False)  # EOF: daemon died or closed us -> disappear, desktop is restored
            self.quit(); return False
        cmd = line.split()
        if not cmd:
            return True
        if cmd[0] == "show":
            self.end_lock()
            self.state["shown"] = True
            for w in self.windows:
                w.present(); w.fade_to(self.state["opacity"])
        elif cmd[0] == "lock" and len(cmd) >= 3:
            self.start_lock(float(cmd[1]), cmd[2], len(cmd) > 3 and cmd[3] == "face")
        elif cmd[0] == "unlock":
            self.end_lock()
        elif cmd[0] == "hide":
            self.end_lock()
            self.state["shown"] = False
            for w in self.windows:
                w.fade_to(0.0, 100)
        elif cmd[0] == "set" and len(cmd) >= 3:
            self.state["opacity"] = min(max(float(cmd[1]), 0.05), MAX_OPACITY)
            self.state["pattern"] = cmd[2]
            for w in self.windows:
                w.area.queue_draw()
                if self.state["shown"]:
                    w.set_opacity(self.state["opacity"])
        elif cmd[0] == "quit":
            self.quit(); return False
        return True


class InputNotify:
    @staticmethod
    def unlock():
        try: ipc.request({"cmd": "unlock"}, timeout=1.0)
        except Exception: pass


if __name__ == "__main__":
    OverlayApp().run([])
