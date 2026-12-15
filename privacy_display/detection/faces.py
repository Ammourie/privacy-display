"""Local face detection with OpenCV YuNet (CPU, ~230 KB ONNX). Nothing leaves the machine."""
import os
import cv2

MODEL = os.path.join(os.path.dirname(__file__), "..", "resources", "face_detection_yunet_2022mar.onnx")
WIDTH = 320  # downscale for speed


class FaceCounter:
    def __init__(self, sensitivity=0.6):
        self.det = cv2.FaceDetectorYN.create(os.path.abspath(MODEL), "", (WIDTH, 240),
                                             self.threshold(sensitivity), 0.3, 50)

    @staticmethod
    def threshold(sensitivity):
        return 0.9 - 0.5 * min(max(sensitivity, 0), 1)   # 0.6 default -> 0.6

    def set_sensitivity(self, s):
        self.det.setScoreThreshold(self.threshold(s))

    def count(self, frame) -> int:
        h, w = frame.shape[:2]
        small = cv2.resize(frame, (WIDTH, int(h * WIDTH / w)))
        self.det.setInputSize((small.shape[1], small.shape[0]))
        _, faces = self.det.detect(small)
        return 0 if faces is None else len(faces)

    def detect(self, frame):
        """Faces as YuNet rows in ORIGINAL frame coordinates (needed for recognition crops)."""
        h, w = frame.shape[:2]
        small = cv2.resize(frame, (WIDTH, int(h * WIDTH / w)))
        self.det.setInputSize((small.shape[1], small.shape[0]))
        _, faces = self.det.detect(small)
        if faces is None: return []
        k = w / WIDTH
        faces = faces.copy(); faces[:, :14] *= k
        return list(faces)
