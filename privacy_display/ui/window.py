import json, subprocess
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, GLib
from .. import ipc
from ..config import PATTERNS
from ..system import autostart, launcher
from ..shortcuts import cinnamon


def call(msg):
    try: return ipc.request(msg, timeout=1.5)
    except Exception: return None


def card(*children, spacing=10):
    b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing); b.add_css_class("card")
    for c in children: b.append(c)
    return b


def label(text, css=None, wrap=False):
    l = Gtk.Label(label=text, xalign=0, wrap=wrap)
    if css: l.add_css_class(css)
    return l


def row(title, widget, sub=None):
    r = Gtk.Box(spacing=12)
    col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL); col.set_hexpand(True)
    col.append(label(title))
    if sub: col.append(label(sub, "note", True))
    r.append(col); widget.set_valign(Gtk.Align.CENTER); r.append(widget)
    return r


class MainWindow(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Privacy Display", default_width=900, default_height=640)
        self.cfg = {}; self._lock = False; self._debounce = {}
        # closing only minimizes: protection keeps running; force-quit lives in the tray menu
        self.connect("close-request", lambda w: (w.minimize(), True)[1])
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=180)
        self.stack.set_hexpand(True)
        pages = [("Dashboard", self.p_dashboard), ("General", self.p_general), ("Privacy Overlay", self.p_overlay),
                 ("Webcam Detection", self.p_webcam), ("Application Rules", self.p_rules),
                 ("Keyboard Shortcuts", self.p_shortcuts), ("Startup & Performance", self.p_startup)]
        self.nav = Gtk.ListBox(); self.nav.add_css_class("sidebar"); self.nav.set_size_request(220, -1)
        for name, builder in pages:
            sc = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=24, margin_bottom=24, margin_start=28, margin_end=28)
            box.append(label(name, "title")); builder(box); sc.set_child(box)
            self.stack.add_named(sc, name)
            l = label(name, "nav"); l.name = name; self.nav.append(l)
        self.nav.connect("row-selected", lambda lb, r: r and self.stack.set_visible_child_name(r.get_child().name))
        self.nav.select_row(self.nav.get_row_at_index(0))
        root = Gtk.Box(); root.add_css_class("root"); root.append(self.nav); root.append(self.stack)
        self.set_child(root)
        GLib.timeout_add_seconds(1, self.poll); self.poll()

    # ---------- settings plumbing
    def put(self, **vals):
        if self._lock: return
        s = call({"cmd": "set", "values": vals})
        if s: self.cfg = s["config"]

    def put_later(self, key, val, ms=250):
        if self._lock: return
        if key in self._debounce: GLib.source_remove(self._debounce[key])
        def go():
            self._debounce.pop(key, None); self.put(**{key: val}); return False
        self._debounce[key] = GLib.timeout_add(ms, go)

    def switch(self, key):
        s = Gtk.Switch(); s.connect("state-set", lambda w, st: (self.put(**{key: st}), False)[1]); self.sw[key] = s; return s

    def scale(self, key, lo, hi, step):
        sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, step)
        sc.set_size_request(260, -1); sc.set_draw_value(True)
        sc.connect("value-changed", lambda w: self.put_later(key, round(w.get_value(), 2))); self.sc[key] = sc; return sc

    sw = property(lambda s: s.__dict__.setdefault("_sw", {}))
    sc = property(lambda s: s.__dict__.setdefault("_sc", {}))

    # ---------- pages
    def p_dashboard(self, box):
        self.status = label("…", "big-status"); self.mode = label("", "note")
        self.camst = label("", "note")
        self.btn = Gtk.Button(label="Turn privacy ON"); self.btn.add_css_class("cta"); self.btn.set_halign(Gtk.Align.START)
        self.btn.connect("clicked", lambda *_: call({"cmd": "toggle"}))
        panic = Gtk.Button(label="Emergency disable"); panic.add_css_class("panic"); panic.set_halign(Gtk.Align.START)
        panic.connect("clicked", lambda *_: subprocess.Popen([launcher.path("privacyctl"), "panic"]))
        box.append(card(label("PROTECTION", "h2"), self.status, self.mode, self.btn))
        box.append(card(label("WEBCAM DETECTION", "h2"), self.camst))
        box.append(card(label("EMERGENCY", "h2"), panic,
                        label("Also available as a global shortcut, and from the tray menu.", "note")))
        box.append(label("This is a software privacy filter: it dims and obscures the screen for everyone, including you. "
                         "It cannot restrict viewing angles like Samsung's hardware Privacy Display, and face detection "
                         "cannot tell whether someone is actually reading your screen.", "note", True))

    def p_general(self, box):
        import os
        sess = os.environ.get("XDG_SESSION_TYPE", "unknown")
        ok = sess == "x11"
        box.append(card(label("SESSION", "h2"), label("Display server: " + sess + ("  ✓ fully supported" if ok else "  ⚠ overlay and app rules need X11"), "on" if ok else "warn"),
                        label("On Wayland there is no stable way to draw a click-through overlay or read the focused window, so those features are unavailable.", "note", True)))
        box.append(card(label("HOW IT WORKS", "h2"),
                        label("A background service owns the state; this window, the tray icon and keyboard shortcuts are just remote controls. "
                              "If this window is closed, protection keeps working. If the service dies, the overlay disappears with it.", "note", True)))

    def p_overlay(self, box):
        dd = Gtk.DropDown.new_from_strings(list(PATTERNS)); self.pattern = dd
        dd.connect("notify::selected", lambda w, _: self.put(pattern=PATTERNS[w.get_selected()]))
        box.append(card(row("Opacity", self.scale("opacity", 0.05, 0.95, 0.05), "Capped at 95% so the screen is never fully black."),
                        row("Pattern", dd, "solid · lines · dots · noise"),
                        label("The overlay is click-through: it never blocks the mouse or keyboard. Multi-monitor is handled automatically.", "note", True)))

    def p_webcam(self, box):
        box.append(card(row("Webcam monitoring", self.sw.setdefault("webcam_enabled2", self.switch("webcam_enabled")),
                            "Local only. Frames are processed in memory, never saved or uploaded. The camera light is on while monitoring."),
                        row("Sensitivity", self.scale("sensitivity", 0, 1, 0.05)),
                        row("Check interval (s)", self.scale("detect_interval", 0.1, 5, 0.1), "Higher = lower CPU use."),
                        row("Activation delay (s)", self.scale("activate_delay", 0, 5, 0.5), "Extra face must persist this long."),
                        row("Restore delay (s)", self.scale("restore_delay", 0, 20, 1), "Protection stays on this long after it leaves."),
                        label("OWNER GUARD", "h2"),
                        row("Lock for any face that is not mine", self.switch("guard_enabled"),
                            "Locks the screen and takes over mouse/keyboard when an unknown face appears. Unlocks when you are seen alone, after the time limit, or with your secret key combo."),
                        self.owner_row(),
                        label("Face data is stored only as numbers in ~/.config/privacy-display/faces/ (no photos). The secret unlock combo is set with: privacyctl set unlock_combo=ctrl+alt+shift+f11",
                              "note", True),
                        label("Detects faces only. It cannot determine gaze or whether someone is reading.", "note", True)))

    def owner_row(self):
        """Authorized faces: list with per-person add-samples / remove, plus add-a-person and verify."""
        self.owner_lbl = label("", "note")
        self.faces_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self._faces_shown = None
        self.new_face = Gtk.Entry(placeholder_text="Name, e.g. Sara"); self.new_face.set_hexpand(True)
        add = Gtk.Button(label="Add person"); add.connect("clicked", self.add_face)
        self.new_face.connect("activate", self.add_face)
        bv = Gtk.Button(label="Verify face"); bv.connect("clicked", lambda *_: self.open_scan("verify"))
        line = Gtk.Box(spacing=8); [line.append(w) for w in (self.new_face, add, bv)]
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        for w in (label("AUTHORIZED FACES", "h2"), self.owner_lbl, self.faces_box, line,
                  label("Everyone listed here counts as 'me': the screen only locks for faces that are not on this list. "
                        "Enrolling guides you through 6 head poses; adding samples later improves recognition in other light.", "note", True)):
            box.append(w)
        return box

    def open_scan(self, mode, name=None, append=False):
        from .scan import ScanDialog
        ScanDialog(self, mode, name, append).present()

    def add_face(self, *_):
        n = self.new_face.get_text().strip()
        if not n: n = "Owner"
        self.new_face.set_text(""); self.open_scan("enroll", n, False)

    def render_faces(self, profiles):
        while (c := self.faces_box.get_first_child()): self.faces_box.remove(c)
        if not profiles:
            self.faces_box.append(label("Nobody enrolled yet — type a name below and press Add person.", "note"))
        for p in profiles:
            more = Gtk.Button(label="Add samples"); more.connect("clicked", lambda _b, n=p["name"]: self.open_scan("enroll", n, True))
            rm = Gtk.Button(label="Remove"); rm.connect("clicked", lambda _b, n=p["name"]: call({"cmd": "forget", "name": n}))
            r = Gtk.Box(spacing=8); l = Gtk.Label(label="%s  ·  %d samples" % (p["name"], p["samples"]), xalign=0); l.set_hexpand(True)
            for w in (l, more, rm): r.append(w)
            self.faces_box.append(r)

    def p_rules(self, box):
        self.rules_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.new_match = Gtk.Entry(placeholder_text="App name or window title, e.g. keepassxc"); self.new_match.set_hexpand(True)
        self.new_action = Gtk.DropDown.new_from_strings(["Turn privacy ON", "Exclude (never dim)"])
        add = Gtk.Button(label="Add"); add.connect("clicked", self.add_rule)
        line = Gtk.Box(spacing=8); [line.append(w) for w in (self.new_match, self.new_action, add)]
        box.append(card(label("Matched case-insensitively against the window class and title.", "note"), self.rules_box, line))

    def add_rule(self, *_):
        m = self.new_match.get_text().strip()
        if not m: return
        rules = list(self.cfg.get("app_rules", [])) + [{"match": m, "action": ["on", "exclude"][self.new_action.get_selected()]}]
        self.put(app_rules=rules); self.new_match.set_text(""); self.render_rules()

    def render_rules(self):
        while (c := self.rules_box.get_first_child()): self.rules_box.remove(c)
        for i, r in enumerate(self.cfg.get("app_rules", [])):
            rm = Gtk.Button(label="Remove")
            rm.connect("clicked", lambda _b, i=i: (self.put(app_rules=[x for j, x in enumerate(self.cfg["app_rules"]) if j != i]), self.render_rules()))
            self.rules_box.append(row(r["match"], rm, "Turn privacy ON" if r["action"] == "on" else "Exclude"))

    def p_shortcuts(self, box):
        self.e_toggle = Gtk.Entry(); self.e_panic = Gtk.Entry()
        apply = Gtk.Button(label="Apply shortcuts")
        def go(*_):
            self.put(shortcut_toggle=self.e_toggle.get_text(), shortcut_panic=self.e_panic.get_text())
            class C: pass
            c = C(); c.shortcut_toggle, c.shortcut_panic = self.e_toggle.get_text(), self.e_panic.get_text()
            cinnamon.install(c)
        apply.connect("clicked", go)
        box.append(card(row("Toggle privacy", self.e_toggle, "Cinnamon format, e.g. <Super><Shift>p"),
                        row("Emergency disable", self.e_panic, "Works even if this app is closed."), apply))

    def p_startup(self, box):
        box.append(card(row("Start automatically at login", self.switch("autostart"), "Starts the background service and tray icon."),
                        row("Lock screen at login", self.switch("lock_on_start"), "Solid black screen at startup; the Unlock button asks for your system password."),
                        label("Idle cost: the service sleeps between events; the camera is only open while monitoring is enabled.", "note", True)))
        orig = self.sw["autostart"]; orig.connect("state-set", lambda w, st: (autostart.set_enabled(st), False)[1])

    # ---------- refresh
    def poll(self):
        s = call({"cmd": "status"})
        if not s:
            self.status.set_label("Service not running"); self.status.set_css_classes(["big-status", "bad"])
            launcher.ensure_daemon(); return True
        self.cfg = s["config"]; self._lock = True
        try:
            for k, w in self.sw.items():
                v = self.cfg.get(k.rstrip("2"))
                if v is not None and w.get_active() != v: w.set_active(v)
            for k, w in self.sc.items():
                if abs(w.get_value() - self.cfg[k]) > 1e-6 and not w.has_focus(): w.set_value(self.cfg[k])
            self.pattern.set_selected(PATTERNS.index(self.cfg["pattern"]))
            if not self.e_toggle.has_focus(): self.e_toggle.set_text(self.cfg["shortcut_toggle"])
            if not self.e_panic.has_focus(): self.e_panic.set_text(self.cfg["shortcut_panic"])
            if getattr(self, "_rules_shown", None) != self.cfg["app_rules"]:
                self.render_rules(); self._rules_shown = list(self.cfg["app_rules"])
        finally:
            self._lock = False
        a = s["active"]
        self.status.set_label("Protected" if a else "Not protected")
        self.status.set_css_classes(["big-status", "on" if a else "off"])
        self.mode.set_label("Mode: " + s["mode"])
        self.btn.set_label("Turn privacy OFF" if a else "Turn privacy ON")
        (self.btn.add_css_class if a else self.btn.remove_css_class)("active")
        w = s.get("webcam", {})
        txt = {"watching": "● Monitoring — %d face(s) visible" % w.get("faces", 0), "off": "Monitoring is off",
               "camera-lost": "Camera unavailable — retrying", "starting": "Starting…",
               "error": "Detector error: " + str(w.get("error"))}.get(w.get("state"), w.get("state", ""))
        self.camst.set_label(txt)
        profs = w.get("profiles", [])
        if profs != self._faces_shown:
            self.render_faces(profs); self._faces_shown = profs
        self.owner_lbl.set_label("%d person(s) authorized" % len(profs) if profs else "No face enrolled")
        if s.get("locked"): self.status.set_label("LOCKED (unknown face)")
        return True
