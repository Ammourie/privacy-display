"""X11 helpers: click-through windows, always-on-top, active window."""
from Xlib import X, display, Xatom
from Xlib.ext import shape


def make_click_through(xid: int):
    """Give the window an empty INPUT shape so every click/key passes through."""
    d = display.Display()
    try:
        w = d.create_resource_object("window", xid)
        w.shape_rectangles(shape.SO.Set, shape.SK.Input, 0, 0, 0, [])
        d.sync()
    finally:
        d.close()


def set_overlay_state(xid: int):
    """Above, sticky, skip taskbar/pager via _NET_WM_STATE client messages."""
    d = display.Display()
    try:
        root = d.screen().root
        w = d.create_resource_object("window", xid)
        names = ["_NET_WM_STATE_ABOVE", "_NET_WM_STATE_STICKY",
                 "_NET_WM_STATE_SKIP_TASKBAR", "_NET_WM_STATE_SKIP_PAGER"]
        from Xlib.protocol import event
        state = d.intern_atom("_NET_WM_STATE")
        for n in names:
            ev = event.ClientMessage(window=w, client_type=state,
                                     data=(32, [1, d.intern_atom(n), 0, 1, 0]))
            root.send_event(ev, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
        d.sync()
    finally:
        d.close()


def active_window_class():
    """Return (wm_class_instance, wm_class, title) of the focused window, or None."""
    d = display.Display()
    try:
        root = d.screen().root
        prop = root.get_full_property(d.intern_atom("_NET_ACTIVE_WINDOW"), Xatom.WINDOW)
        if not prop or not prop.value or prop.value[0] == 0:
            return None
        w = d.create_resource_object("window", int(prop.value[0]))
        cls = w.get_wm_class() or ("", "")
        name = w.get_full_property(d.intern_atom("_NET_WM_NAME"), 0)
        title = name.value.decode("utf-8", "replace") if name else (w.get_wm_name() or "")
        return cls[0], cls[1], title
    except Exception:
        return None
    finally:
        d.close()
