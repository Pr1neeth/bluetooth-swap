from math import atan2, degrees, exp, isfinite
from statistics import median


TURN_DEGREES = 25
CENTER_DEGREES = 10
HOLD_SECONDS = 0.45
CALIBRATION_SECONDS = 0.7
MAX_FRAME_GAP = 0.25


def yaw_from_matrix(matrix):
    """Return degrees, positive toward the user's right, from an unmirrored frame."""
    # The third column is the face's forward axis in camera coordinates.
    forward_x = float(matrix[0, 2])
    forward_z = float(matrix[2, 2])
    if not (isfinite(forward_x) and isfinite(forward_z)) or forward_z <= 0:
        return None
    return degrees(atan2(-forward_x, forward_z))


class HeadGestures:
    def __init__(self):
        self.selected_device = None
        self.calibrate()

    def calibrate(self):
        self.neutral_yaw = None
        self.last_frame = None
        self._calibration_samples = []
        self._calibration_started = None
        self._reset_motion()
        self.state = "calibrating"

    def _reset_motion(self):
        self.yaw = None
        self.progress = 0.0
        self._candidate_started = None

    def update(self, raw_yaw, now):
        """Consume one sample and return a device only when a gesture completes."""
        gap = None if self.last_frame is None else now - self.last_frame
        self.last_frame = now
        if raw_yaw is None or (gap is not None and gap > MAX_FRAME_GAP):
            self._reset_motion()
            self._calibration_samples.clear()
            self._calibration_started = None
        if raw_yaw is None:
            self.state = "face_missing"
            return None

        if self.neutral_yaw is None:
            return self._collect_neutral(raw_yaw, now)

        relative_yaw = raw_yaw - self.neutral_yaw
        if self.yaw is None:
            self.yaw = relative_yaw
        else:
            weight = 1 - exp(-gap / 0.08)
            self.yaw += weight * (relative_yaw - self.yaw)

        device = None
        if max(abs(relative_yaw), abs(self.yaw)) <= CENTER_DEGREES:
            device = "Laptop"
        elif min(abs(relative_yaw), abs(self.yaw)) >= TURN_DEGREES and relative_yaw * self.yaw > 0:
            device = "Phone"

        if device is None or device == self.selected_device:
            self._candidate_started = None
            self.progress = 0.0
            self.state = "ready"
            return None

        self.state = "holding"
        if self._candidate_started is None:
            self._candidate_started = now
        self.progress = min(1.0, (now - self._candidate_started) / HOLD_SECONDS)
        if self.progress < 1.0:
            return None

        return self._select_device(device)

    def _select_device(self, device):
        self._candidate_started = None
        self.progress = 0.0
        self.state = "ready"
        if device == self.selected_device:
            return None
        self.selected_device = device
        return device

    def _collect_neutral(self, yaw, now):
        self.state = "calibrating"
        self._calibration_samples.append(yaw)
        if self._calibration_started is None or (
            max(self._calibration_samples) - min(self._calibration_samples) > 8
        ):
            self._calibration_started = now
            self._calibration_samples = [yaw]
        self.progress = min(1.0, (now - self._calibration_started) / CALIBRATION_SECONDS)
        if self.progress < 1.0:
            return None
        self.neutral_yaw = median(self._calibration_samples)
        self._calibration_samples.clear()
        self.yaw = 0.0
        return self._select_device("Laptop")
