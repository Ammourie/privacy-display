"""Global shortcuts through Cinnamon custom keybindings (gsettings). Work even if the GUI is closed."""
import subprocess
from ..system import launcher

BASE = "org.cinnamon.desktop.keybindings"
ITEMS = {"privacy-display-toggle": ("Privacy Display: toggle", "toggle", "shortcut_toggle"),
         "privacy-display-panic": ("Privacy Display: EMERGENCY DISABLE", "panic", "shortcut_panic")}


def _gs(*a):
    return subprocess.run(["gsettings", *a], capture_output=True, text=True).stdout.strip()


def install(cfg):
    lst = eval(_gs("get", BASE, "custom-list").replace("@as ", "") or "[]")
    for key, (name, cmd, attr) in ITEMS.items():
        schema = f"{BASE}.custom-keybinding:/org/cinnamon/desktop/keybindings/custom-keybindings/{key}/"
        _gs("set", schema, "name", name)
        _gs("set", schema, "command", f"{launcher.path('privacyctl')} {cmd}")
        _gs("set", schema, "binding", str([getattr(cfg, attr)]))
        if key not in lst: lst.append(key)
    _gs("set", BASE, "custom-list", str(lst))


def uninstall():
    lst = eval(_gs("get", BASE, "custom-list").replace("@as ", "") or "[]")
    _gs("set", BASE, "custom-list", str([k for k in lst if k not in ITEMS]))
