"""Face-scan dialog: live local preview with scan animation, used for enrollment and verification."""
import base64
import gi
gi.require_version("Gtk", "4.0"); gi.require_version("Gdk", "4.0")
from gi.repository import Gtk, Gdk, GLib
from .. import ipc


def call(msg):
    try: return ipc.request(msg, timeout=1.5)
    except Exception: return None


class ScanDialog(Gtk.Window):
    def __init__(self, parent, mode, name=None, append=False):
        self.name, self.append = name, append
        super().__init__(title=("Add face: %s" % name if name else "Enroll my face") if mode == "enroll" else "Verify face",
                         transient_for=parent, modal=True, default_width=380, resizable=False)
        self.mode, self.done = mode, False
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=16, margin_bottom=16, margin_start=16, margin_end=16)
        self.pic = Gtk.Picture(); self.pic.set_size_request(320, 240); self.pic.set_content_fit(Gtk.ContentFit.CONTAIN)
        self.pic.add_css_class("card")
        self.bar = Gtk.ProgressBar(); self.msg = Gtk.Label(label="Starting camera…", wrap=True)
        self.note = Gtk.Label(label="Processed locally. Nothing is saved or sent; only numeric face data is stored on enrollment.", wrap=True)
        self.note.add_css_class("note")
        row = Gtk.Box(spacing=8, halign=Gtk.Align.END)
        self.again = Gtk.Button(label="Verify again" if mode == "verify" else "Try again"); self.again.set_visible(False)
        self.again.connect("clicked", self.restart)
        close = Gtk.Button(label="Close"); close.connect("clicked", lambda *_: self.close())
        row.append(self.again); row.append(close)
        for w in (self.pic, self.bar, self.msg, self.note, row): box.append(w)
        self.set_child(box)
        self.connect("close-request", self.on_close)
        self.restart()
        self.tid = GLib.timeout_add(150, self.poll)

    def restart(self, *_):
        self.done = False; self.again.set_visible(False)
        call({"cmd": self.mode, "name": self.name, "append": self.append} if self.mode == "enroll" else {"cmd": self.mode})

    def on_close(self, *_):
        GLib.source_remove(self.tid) if self.tid else None
        self.tid = 0
        call({"cmd": "cancel"})
        return False

    def finish(self, text, css):
        self.done = True; self.msg.set_label(text); self.msg.set_css_classes([css])
        self.bar.set_fraction(1.0 if css == "on" else self.bar.get_fraction())
        if self.mode == "verify" or css != "on": self.again.set_visible(True)

    def poll(self):
        r = call({"cmd": "preview"})
        if not r: return True
        w = r["webcam"]
        if r["jpeg"]:
            try:
                self.pic.set_paintable(Gdk.Texture.new_from_bytes(GLib.Bytes.new(base64.b64decode(r["jpeg"]))))
            except Exception: pass
        if self.done: return True
        if w.get("state") == "camera-lost":
            self.msg.set_label("Camera unavailable — close other apps using it"); return True
        if w.get("state") == "error":
            self.finish("Detector error: %s" % w.get("error"), "bad"); return True
        if self.mode == "enroll":
            n, t = w["enroll_n"], w["enroll_total"]
            res = w.get("enroll_result")
            if w["enrolling"]:
                self.bar.set_fraction(n / t); self.msg.set_label(w["enroll_msg"]); self.msg.set_css_classes([])
            elif res == "ok":
                self.finish("✓ " + w["enroll_msg"], "on"); GLib.timeout_add(1500, lambda: (self.close(), False)[1])
            elif res == "fail":
                self.finish("✗ " + w["enroll_msg"], "bad")
        else:
            vr = w.get("verify_result")
            if w["verifying"]:
                self.msg.set_label("Look at the camera… (match is checked against enrolled face)"); self.msg.set_css_classes([])
                self.bar.pulse()
            elif vr:
                self.finish(("✓ " if vr["match"] else "✗ ") + vr["msg"] + ("  (score %.2f)" % vr["score"] if vr["score"] else ""),
                            "on" if vr["match"] else "bad")
        return True
