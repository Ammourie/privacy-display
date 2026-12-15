"""Verify the current user's login password without root, via PAM's setgid helper unix_chkpwd."""
import getpass, os, subprocess

_HELPERS = ("/sbin/unix_chkpwd", "/usr/sbin/unix_chkpwd", "/usr/bin/unix_chkpwd")


def check_password(password: str, user: str = None) -> bool:
    helper = next((h for h in _HELPERS if os.access(h, os.X_OK)), None)
    if helper is None:
        return False
    try:
        r = subprocess.run([helper, user or getpass.getuser(), "nullok"],
                           input=password.encode() + b"\0", capture_output=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0
