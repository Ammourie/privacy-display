"""Webcam monitor thread. Frames live only in memory, are never saved or sent anywhere.
While a face-scan dialog is open, one small annotated preview frame is kept in memory for the local UI."""
import threading, time
import cv2
from ..detection.faces import FaceCounter
from ..detection.guard import Guard
from ..detection.hysteresis import Hysteresis
from ..detection.recognizer import Recognizer, clean_name, cosine

GREEN, RED, YELLOW = (80, 222, 74), (68, 68, 239), (36, 191, 251)   # BGR


class WebcamMonitor:
    # guided enrollment: (prompt, pose test(yaw, pitch_delta)); yaw>0 = head turned to the person's left
    POSES = [
        ("Look straight at the camera", lambda y, p: abs(y) < 0.12),
        ("Slowly turn your head a little to your LEFT", lambda y, p: y > 0.18),
        ("Slowly turn your head a little to your RIGHT", lambda y, p: y < -0.18),
        ("Tilt your chin up slightly", lambda y, p: p < -0.07 and abs(y) < 0.25),
        ("Tilt your chin down slightly", lambda y, p: p > 0.07 and abs(y) < 0.25),
        ("Look straight again and relax your face", lambda y, p: abs(y) < 0.12),
    ]
    PER_POSE = 2              # samples kept per pose
    SAMPLE_GAP = 0.45
    STEP_SECONDS = 10         # a pose that is not reached in time is skipped
    MIN_SAMPLES = 6
    MIN_FACE = 0.14           # face width as a fraction of the frame
    MIN_SCORE = 0.85          # detector confidence
    VERIFY_SECONDS = 6

    def __init__(self, daemon):
        self.d = daemon
        self.thread = None
        self.stop_ev = threading.Event()
        self.state = "off"       # off | starting | watching | camera-lost | error
        self.faces = 0
        self.error = None
        self.owner_present = False
        self.enroll_samples = None   # list while enrolling, else None
        self.enroll_msg = ""
        self.enroll_deadline = 0.0
        self.enroll_name, self.enroll_append, self.enroll_result = 'Owner', False, None
        self.enroll_step = self.enroll_step_n = 0
        self.enroll_step_deadline = 0.0
        self._base_pitch = self._first = None
        self._last_sample = 0.0
        self.verify = None           # dict while verifying
        self.verify_result = None    # {"match": bool, "score": float, "msg": str}
        self.preview = b""
        self.temp = False            # started only for enroll/verify

    # ---------- public
    def status(self):
        rec = Recognizer.load()
        return {"state": self.state, "faces": self.faces, "error": self.error,
                "owner_enrolled": rec is not None, "owner_present": self.owner_present,
                "enrolling": self.enroll_samples is not None, "enroll_msg": self.enroll_msg,
                "enroll_n": self.enroll_step, "enroll_total": len(self.POSES), "enroll_name": self.enroll_name,
                "enroll_result": self.enroll_result, "profiles": Recognizer.profile_counts(),
                "verifying": self.verify is not None, "verify_result": self.verify_result}

    _face_since = None

    def running(self):
        return self.thread is not None and self.thread.is_alive()

    def _start(self):
        self.stop_ev.clear(); self.error = None
        self.thread = threading.Thread(target=self._run, daemon=True); self.thread.start()

    def apply_config(self, cfg):
        want = cfg.webcam_enabled or (cfg.guard_enabled and Recognizer.load() is not None)
        busy = self.enroll_samples is not None or self.verify is not None
        if want and not self.running():
            self.temp = False; self._start()
        elif not want and self.running() and not busy:
            self.stop_ev.set()

    def _ensure_running(self):
        if not self.running():
            self.temp = True; self._start()

    def enroll(self, name="Owner", append=False):
        now = time.monotonic()
        self.verify = None; self.verify_result = None; self.enroll_result = None
        self.enroll_name, self.enroll_append = clean_name(name), bool(append)
        self.enroll_samples = []; self.enroll_msg = self.POSES[0][0]
        self.enroll_step = self.enroll_step_n = 0; self._base_pitch = self._first = None
        self.enroll_deadline = now + 120; self.enroll_step_deadline = now + self.STEP_SECONDS; self._last_sample = 0.0
        self._ensure_running()

    def start_verify(self):
        self.enroll_samples = None
        if Recognizer.load() is None:
            self.verify_result = {"match": False, "score": 0.0, "msg": "No face enrolled yet"}; return
        self.verify_result = None
        self.verify = {"deadline": time.monotonic() + self.VERIFY_SECONDS, "best": -1.0, "hits": 0}
        self._ensure_running()

    def cancel(self):
        self.enroll_samples = None; self.verify = None; self.enroll_msg = ""; self.preview = b""

    # ---------- loop
    def _run(self):
        cap = counter = rec = None
        hyst = guard = None
        self.state = "starting"
        try:
            counter = FaceCounter(self.d.cfg.sensitivity)
            rec = Recognizer(self.d.cfg.match_threshold)
            while not self.stop_ev.is_set():
                cfg = self.d.cfg
                counter.set_sensitivity(cfg.sensitivity)
                rec.threshold = cfg.match_threshold
                rec.reload()
                if hyst is None:
                    hyst = Hysteresis(cfg.activate_delay, cfg.restore_delay, grace=max(1.5, cfg.detect_interval * 3))
                    guard = Guard(min(cfg.activate_delay, 1.0), max(cfg.restore_delay, 2.0), grace=max(1.5, cfg.detect_interval * 3), absent_delay=cfg.absent_delay)
                hyst.activate_delay, hyst.restore_delay = cfg.activate_delay, cfg.restore_delay
                if guard: guard.absent_delay = cfg.absent_delay
                if cap is None:
                    cap = cv2.VideoCapture(cfg.camera_index, cv2.CAP_V4L2)
                    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                ok = cap.isOpened() and cap.grab()
                ok, frame = cap.retrieve() if ok else (False, None)
                if not ok:                       # camera unplugged / busy: retry, never crash
                    self.state, self.faces = "camera-lost", 0
                    cap.release(); cap = None
                    if self.stop_ev.wait(3.0): break
                    continue
                self.state = "watching"
                faces = counter.detect(frame)
                self.faces = len(faces)
                now = time.monotonic()
                scanning = self.enroll_samples is not None or self.verify is not None
                if self.enroll_samples is not None and now > self.enroll_deadline:
                    self.enroll_samples = None; self.enroll_msg = "Enrollment timed out"; self.enroll_result = "fail"; scanning = self.verify is not None
                if self.enroll_samples is not None:
                    self._enroll_step(frame, faces, rec, now)
                elif self.verify is not None:
                    self._verify_step(frame, faces, rec, now)
                elif cfg.guard_enabled and rec.enrolled:
                    flags = [rec.is_owner(frame, f) for f in faces]
                    self.owner_present = any(flags)
                    self.d.set_locked(guard.update(now, unknown=not all(flags) and bool(flags), owner=self.owner_present, absent=not flags))
                    if self.d.boot_locked:       # login lock: owner alone in view for ~1 s unlocks
                        if flags and all(flags):
                            self._face_since = self._face_since or now
                            if now - self._face_since >= 1.0:
                                self._face_since = None; self.d.face_unlock()
                        else:
                            self._face_since = None
                if cfg.webcam_enabled and not scanning:
                    self.d.set_source("camera", hyst.update(now, self.faces >= 2))
                del frame
                scanning = self.enroll_samples is not None or self.verify is not None
                if not scanning: self.preview = b""
                if self.temp and not scanning and not cfg.webcam_enabled and not cfg.guard_enabled:
                    break
                if self.stop_ev.wait(0.12 if scanning else cfg.detect_interval): break
        except Exception as e:                   # detector failure must not take the daemon down
            self.error = str(e)[:200]
            self.stop_ev.set()
        finally:
            if cap is not None: cap.release()    # camera LED off as soon as monitoring stops
            self.state, self.faces, self.owner_present = ("error" if self.error else "off"), 0, False
            self.enroll_samples = None; self.verify = None; self.preview = b""
            self.d.set_source("camera", False)

    # ---------- scan steps
    @staticmethod
    def _pose(f):
        """(yaw, pitch) from YuNet landmarks: re, le, nose, mouth-r, mouth-l."""
        re_, le, nose, mr, ml = [(float(f[4 + 2 * i]), float(f[5 + 2 * i])) for i in range(5)]
        eye_d = abs(le[0] - re_[0]) + 1e-6
        yaw = (nose[0] - (re_[0] + le[0]) / 2) / eye_d
        ey, my = (re_[1] + le[1]) / 2, (mr[1] + ml[1]) / 2
        return yaw, (nose[1] - ey) / (my - ey + 1e-6)

    def _enroll_fail(self, msg):
        self.enroll_samples = None; self.enroll_msg = msg; self.enroll_result = "fail"

    def _enroll_step(self, frame, faces, rec, now):
        total = len(self.POSES)
        prog = self.enroll_step / total
        if len(faces) != 1:
            self.enroll_msg = "Exactly one face must be visible (%d seen)" % len(faces)
            self.enroll_step_deadline = now + self.STEP_SECONDS
            self._render(frame, faces, [RED] * len(faces), self.enroll_msg, prog); return
        f = faces[0]
        if f[14] < self.MIN_SCORE or f[2] < self.MIN_FACE * frame.shape[1]:
            self.enroll_msg = "Move closer and face the light"
            self.enroll_step_deadline = now + self.STEP_SECONDS
            self._render(frame, faces, [YELLOW], self.enroll_msg, prog); return
        yaw, pitch = self._pose(f)
        prompt, test = self.POSES[self.enroll_step]
        if self._base_pitch is None and abs(yaw) < 0.12:
            self._base_pitch = pitch
        ok = test(yaw, pitch - (self._base_pitch if self._base_pitch is not None else pitch))
        self.enroll_msg = "%s  (%d/%d)" % (prompt, self.enroll_step + 1, total)
        if now > self.enroll_step_deadline:
            self._next_step(rec, now)
        elif ok and now - self._last_sample >= self.SAMPLE_GAP:
            emb = rec.embed(frame, f)
            if self._first is None:
                if rec.enrolled:
                    best, who = rec.score_named(emb)
                    if best >= rec.threshold and who != self.enroll_name:
                        self._enroll_fail("This face is already enrolled as \u201c%s\u201d" % who); return
                self._first = emb
            elif cosine(emb, self._first) < 0.25:
                self.enroll_msg = "Different face detected — only one person in view, please"
                self._render(frame, faces, [RED], self.enroll_msg, prog); return
            self.enroll_samples.append(emb); self._last_sample = now; self.enroll_step_n += 1
            if self.enroll_step_n >= self.PER_POSE:
                self._next_step(rec, now)
        if self.enroll_samples is not None:
            self._render(frame, faces, [GREEN if ok else YELLOW], self.enroll_msg, self.enroll_step / total)

    def _next_step(self, rec, now):
        self.enroll_step += 1; self.enroll_step_n = 0
        self.enroll_step_deadline = now + self.STEP_SECONDS
        if self.enroll_step < len(self.POSES):
            self.enroll_msg = self.POSES[self.enroll_step][0]; return
        if len(self.enroll_samples) < self.MIN_SAMPLES:
            self._enroll_fail("Not enough good samples — try again in better light"); return
        name = Recognizer.save_profile(self.enroll_name, self.enroll_samples, self.enroll_append)
        self.enroll_samples = None; self.enroll_msg = "Enrolled \u201c%s\u201d" % name; self.enroll_result = "ok"

    def _verify_step(self, frame, faces, rec, now):
        v = self.verify
        res = [rec.score_named(rec.embed(frame, f)) for f in faces]
        scores = [r[0] for r in res]
        if res:
            top = max(res, key=lambda r: r[0])
            if top[0] > v["best"]: v["best"], v["who"] = top
        hit = any(sc >= rec.threshold for sc in scores)
        v["hits"] = v.get("hits", 0) + 1 if hit else 0      # two matching frames in a row
        cols = [GREEN if sc >= rec.threshold else RED for sc in scores]
        left = max(0.0, v["deadline"] - now)
        if v["hits"] >= 2 or left <= 0:
            if v["hits"] >= 2:
                self.verify_result = {"match": True, "score": round(v["best"], 2), "who": v.get("who"),
                                      "msg": "Match — %s" % v.get("who")}
            elif v["best"] < 0:
                self.verify_result = {"match": False, "score": 0.0, "msg": "No face seen"}
            else:
                self.verify_result = {"match": False, "score": round(v["best"], 2), "msg": "No match — this face is NOT enrolled"}
            self.verify = None
            self._render(frame, faces, cols or [RED], self.verify_result["msg"], 1.0)
            return
        self._render(frame, faces, cols or [YELLOW], "Verifying… %ds" % (left + 0.99), 1 - left / self.VERIFY_SECONDS)

    def _render(self, frame, faces, colors, text, progress):
        """Annotated 320px JPEG preview: face boxes, animated scan line, progress bar. In memory only."""
        img = cv2.resize(frame, (320, int(frame.shape[0] * 320 / frame.shape[1])))
        k = 320 / frame.shape[1]
        t = time.monotonic()
        for f, col in zip(faces, colors):
            x, y, w, h = [int(v * k) for v in f[:4]]
            L = max(10, w // 5)
            for (px, py, dx, dy) in ((x, y, 1, 1), (x + w, y, -1, 1), (x, y + h, 1, -1), (x + w, y + h, -1, -1)):
                cv2.line(img, (px, py), (px + dx * L, py), col, 2); cv2.line(img, (px, py), (px, py + dy * L), col, 2)
            sy = y + int(((t * 0.8) % 1.0) * h)               # sweeping scan line
            cv2.line(img, (x, sy), (x + w, sy), col, 1)
        hh = img.shape[0]
        cv2.rectangle(img, (0, hh - 6), (int(320 * max(0, min(progress, 1))), hh), YELLOW if progress < 1 else GREEN, -1)
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 70])
        self.preview = buf.tobytes() if ok else b""
