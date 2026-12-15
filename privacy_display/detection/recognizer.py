"""Face recognition with OpenCV SFace. Several authorized people ("profiles") are supported.
Only 128-float embeddings are stored (never images): ~/.config/privacy-display/faces/<name>.npy"""
import os, re
import cv2, numpy as np
from ..config import CONFIG_DIR

MODEL = os.path.join(os.path.dirname(__file__), "..", "resources", "face_recognition_sface_2021dec.onnx")
FACES_DIR = os.path.join(CONFIG_DIR, "faces")
LEGACY_FILE = os.path.join(CONFIG_DIR, "owner.npy")
DEFAULT_NAME = "Owner"


def clean_name(name) -> str:
    n = re.sub(r"[^\w \-]", "", str(name or ""), flags=re.UNICODE).strip()[:30]
    return n or DEFAULT_NAME


def _migrate():
    """Old single-owner file -> faces/Owner.npy."""
    if os.path.exists(LEGACY_FILE):
        os.makedirs(FACES_DIR, exist_ok=True)
        dst = os.path.join(FACES_DIR, DEFAULT_NAME + ".npy")
        if not os.path.exists(dst):
            os.replace(LEGACY_FILE, dst)
        else:
            os.unlink(LEGACY_FILE)


def _stack(arrs):
    return np.concatenate(arrs, axis=0) if arrs else None


def cosine(a, b) -> float:
    a = a / (np.linalg.norm(a) + 1e-9); b = b / (np.linalg.norm(b) + 1e-9)
    return float(a @ b)


class Recognizer:
    def __init__(self, threshold=0.363):
        self.rec = cv2.FaceRecognizerSF.create(os.path.abspath(MODEL), "")
        self.threshold = threshold
        self.reload()

    # ---- storage (static: usable without loading the model)
    @staticmethod
    def profiles() -> dict:
        _migrate()
        out = {}
        try: names = sorted(f[:-4] for f in os.listdir(FACES_DIR) if f.endswith(".npy"))
        except OSError: return out
        for n in names:
            try:
                a = np.load(os.path.join(FACES_DIR, n + ".npy"))
                if a.ndim == 2 and len(a): out[n] = a
            except (OSError, ValueError): pass
        return out

    @staticmethod
    def load():
        """All authorized embeddings stacked, or None when nobody is enrolled."""
        return _stack(list(Recognizer.profiles().values()))

    @staticmethod
    def profile_counts() -> list:
        return [{"name": n, "samples": int(len(a))} for n, a in Recognizer.profiles().items()]

    @staticmethod
    def save_profile(name, embeddings, append=False):
        name = clean_name(name)
        os.makedirs(FACES_DIR, exist_ok=True)
        arr = np.array(embeddings, dtype=np.float32)
        path = os.path.join(FACES_DIR, name + ".npy")
        if append and os.path.exists(path):
            try: arr = np.concatenate([np.load(path), arr], axis=0)[-60:]   # keep the newest 60
            except (OSError, ValueError): pass
        np.save(path, arr)
        os.chmod(path, 0o600)
        return name

    @staticmethod
    def forget(name=None):
        """Delete one profile, or all when name is None."""
        _migrate()
        names = [clean_name(name)] if name else [p["name"] for p in Recognizer.profile_counts()]
        for n in names:
            try: os.unlink(os.path.join(FACES_DIR, n + ".npy"))
            except FileNotFoundError: pass

    # ---- matching
    def reload(self):
        self.prof = Recognizer.profiles()
        self.owner = _stack(list(self.prof.values()))

    @property
    def enrolled(self): return self.owner is not None and len(self.owner) > 0

    def embed(self, frame, face_row):
        return self.rec.feature(self.rec.alignCrop(frame, face_row)).flatten()

    def score_named(self, emb):
        """(best cosine score, profile name) over all enrolled people."""
        best, who = -1.0, None
        e = emb / (np.linalg.norm(emb) + 1e-9)
        for n, a in self.prof.items():
            s = float(((a / (np.linalg.norm(a, axis=1, keepdims=True) + 1e-9)) @ e).max())
            if s > best: best, who = s, n
        return best, who

    def score(self, emb):
        return self.score_named(emb)[0] if self.prof else -1.0

    def is_owner(self, frame, face_row) -> bool:
        return self.enrolled and self.score(self.embed(frame, face_row)) >= self.threshold
