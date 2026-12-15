"""Persistent settings (JSON in ~/.config/privacy-display/config.json)."""
import json, os, tempfile
from dataclasses import dataclass, field, asdict, fields

CONFIG_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")), "privacy-display")
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")

MAX_OPACITY = 0.95  # safety: the screen can never go fully black
PATTERNS = ("solid", "lines", "dots", "noise")


@dataclass
class Config:
    opacity: float = 0.6
    pattern: str = "solid"
    monitors: list = field(default_factory=list)  # empty = all monitors
    # webcam
    webcam_enabled: bool = False
    camera_index: int = 0
    detect_interval: float = 0.5   # seconds between processed frames
    sensitivity: float = 0.6       # 0..1 (higher = detects smaller/fainter faces)
    activate_delay: float = 1.0    # seconds a 2nd face must persist
    restore_delay: float = 4.0     # seconds of "alone" before restoring
    # owner guard: any face that is not the enrolled owner locks the screen
    guard_enabled: bool = False
    unlock_combo: str = "ctrl+alt+shift+f11"   # hidden key combo, not shown in the UI
    absent_delay: float = 2.0                   # no face in view (or camera covered) this long => lock
    lockdown_max_minutes: float = 30.0          # safety: a lock always ends eventually
    guard_pause_minutes: float = 10.0           # guard sleeps this long after a manual unlock
    match_threshold: float = 0.363              # SFace cosine threshold
    # app rules: [{"match": "keepassxc", "action": "on"|"exclude"}]
    app_rules: list = field(default_factory=list)
    # shortcuts / startup
    shortcut_toggle: str = "<Super><Shift>p"
    shortcut_panic: str = "<Super><Shift>Escape"
    autostart: bool = False
    lock_on_start: bool = True      # black lock screen (system password to unlock) when started at login

    def sanitize(self):
        self.opacity = min(max(float(self.opacity), 0.05), MAX_OPACITY)
        if self.pattern not in PATTERNS:
            self.pattern = "solid"
        self.detect_interval = min(max(float(self.detect_interval), 0.1), 5.0)
        self.sensitivity = min(max(float(self.sensitivity), 0.0), 1.0)
        self.activate_delay = max(float(self.activate_delay), 0.0)
        self.restore_delay = max(float(self.restore_delay), 0.0)
        self.absent_delay = max(float(self.absent_delay), 0.5)
        return self


def load(path=CONFIG_PATH) -> Config:
    try:
        with open(path) as f:
            raw = json.load(f)
    except (OSError, ValueError):
        return Config()
    known = {f.name for f in fields(Config)}
    return Config(**{k: v for k, v in raw.items() if k in known}).sanitize()


def save(cfg: Config, path=CONFIG_PATH):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path))
    with os.fdopen(fd, "w") as f:
        json.dump(asdict(cfg.sanitize()), f, indent=2)
    os.replace(tmp, path)  # atomic
