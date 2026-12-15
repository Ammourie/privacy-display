import sys
import gi
gi.require_version("Gtk", "4.0"); gi.require_version("Gdk", "4.0")
from gi.repository import Gtk, Gdk, Gio
from .ui.style import CSS
from .ui.window import MainWindow
from .system import launcher


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="org.privacydisplay.App", flags=Gio.ApplicationFlags.DEFAULT_FLAGS)

    def do_activate(self):
        Gtk.Settings.get_default().set_property("gtk-application-prefer-dark-theme", True)
        p = Gtk.CssProvider(); p.load_from_data(CSS.encode())
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), p, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        launcher.ensure_daemon()
        w = self.props.active_window or MainWindow(self)
        w.present()


def main():
    return App().run(sys.argv[:1])


if __name__ == "__main__":
    sys.exit(main())
