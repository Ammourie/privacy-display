import os, tempfile
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
import numpy as np
from privacy_display.detection import recognizer as R
from privacy_display.camera.monitor import WebcamMonitor


def test_profiles_and_migration():
    os.makedirs(R.CONFIG_DIR, exist_ok=True)
    np.save(R.LEGACY_FILE, np.eye(4, 128, dtype=np.float32))
    assert [p["name"] for p in R.Recognizer.profile_counts()] == ["Owner"]
    assert not os.path.exists(R.LEGACY_FILE)
    R.Recognizer.save_profile("Sara", np.ones((3, 128)))
    R.Recognizer.save_profile("Sara", np.ones((2, 128)), append=True)
    counts = {p["name"]: p["samples"] for p in R.Recognizer.profile_counts()}
    assert counts == {"Owner": 4, "Sara": 5}
    assert R.Recognizer.load().shape == (9, 128)
    R.Recognizer.forget("Sara")
    assert [p["name"] for p in R.Recognizer.profile_counts()] == ["Owner"]
    R.Recognizer.forget()
    assert R.Recognizer.load() is None


def test_names_and_pose():
    assert R.clean_name("../x/y") == "xy" and R.clean_name("") == "Owner"
    f = np.zeros(15); f[4:14] = [100, 100, 140, 100, 120, 120, 105, 150, 135, 150]   # frontal
    yaw, pitch = WebcamMonitor._pose(f)
    assert abs(yaw) < 0.05
    f[8] = 135                                                                       # nose toward image right
    assert WebcamMonitor._pose(f)[0] > 0.18


if __name__ == "__main__":
    test_profiles_and_migration(); test_names_and_pose(); print("ok")
