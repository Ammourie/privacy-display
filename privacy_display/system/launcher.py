"""Locate the helper launchers (installed in ~/.local/bin, or ./bin in a checkout)."""
import os, shutil, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

def path(name):
    return shutil.which(name) or os.path.join(ROOT, "bin", name)

def ensure_daemon():
    from .. import ipc
    import subprocess
    try:
        ipc.request({"cmd": "status"}, timeout=0.5); return
    except Exception:
        subprocess.Popen([path("privacy-display-daemon")], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
