import os
from . import launcher
FILE = os.path.expanduser("~/.config/autostart/privacy-display.desktop")

def set_enabled(on: bool):
    if not on:
        try: os.unlink(FILE)
        except FileNotFoundError: pass
        return
    os.makedirs(os.path.dirname(FILE), exist_ok=True)
    with open(FILE, "w") as f:
        f.write("[Desktop Entry]\nType=Application\nName=Privacy Display\n"
                f"Exec={launcher.path('privacy-display-daemon')} --with-tray --boot\n"
                "X-GNOME-Autostart-enabled=true\nX-GNOME-Autostart-Delay=1\nNoDisplay=true\n")
