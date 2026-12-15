"""privacyctl: on | off | toggle | status | panic | set key=value ...

`enroll [name]` | `forget [name]` | `faces` | `unlock` also exist (several people can be enrolled). `panic` works even if the daemon is dead: it kills any overlay process directly.
"""
import json, subprocess, sys
from . import ipc


def _daemon_up():
    try: ipc.request({'cmd': 'status'}, timeout=0.5); return True
    except Exception: return False


def main(argv=None):
    a = (argv or sys.argv[1:]) or ["status"]
    cmd = a[0]
    if cmd == "panic":
        try: ipc.request({"cmd": "panic"}, timeout=0.5)
        except Exception: pass
        subprocess.run(["pkill", "-f", "privacy_display.privacy.overlay"])
        print("privacy overlay disabled"); return 0
    if cmd == "unlock" and not _daemon_up():
        subprocess.run(["pkill", "-f", "privacy_display.privacy.overlay"]); print("overlay killed"); return 0
    if cmd == "faces":
        from .detection.recognizer import Recognizer
        for p in Recognizer.profile_counts(): print("%s  (%d samples)" % (p["name"], p["samples"]))
        return 0
    msg = {"cmd": cmd}
    if cmd in ("enroll", "forget") and len(a) > 1:
        msg["name"] = " ".join(a[1:])      # privacyctl enroll Alice | privacyctl forget Alice
    if cmd == "set":
        vals = {}
        for kv in a[1:]:
            k, v = kv.split("=", 1)
            try: v = json.loads(v)
            except ValueError: pass
            vals[k] = v
        msg["values"] = vals
    try:
        print(json.dumps(ipc.request(msg), indent=2))
    except (OSError, ValueError) as e:
        print("daemon not running (%s). Start: python3 -m privacy_display.daemon" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
