import unittest

import numpy as np

from head_gestures import HeadGestures, yaw_from_matrix


class GestureTests(unittest.TestCase):
    def setUp(self):
        self.gestures = HeadGestures()
        self.now = 0

    def feed(self, yaw, frames, interval=0.05):
        devices = []
        for _ in range(frames):
            self.now += interval
            device = self.gestures.update(yaw, self.now)
            if device is not None:
                devices.append(device)
        return devices

    def test_center_selects_laptop_and_either_side_selects_phone(self):
        self.assertEqual(self.feed(7, 20), ["Laptop"])
        self.assertEqual(self.gestures.neutral_yaw, 7)
        self.assertEqual(self.feed(-32, 30), ["Phone"])
        self.assertEqual(self.feed(46, 25), [])
        self.assertEqual(self.feed(7, 25), ["Laptop"])
        self.assertEqual(self.feed(46, 30), ["Phone"])

    def test_brief_or_interrupted_turns_do_not_select(self):
        self.feed(0, 20)
        self.assertEqual(self.feed(36, 8), [])
        self.assertEqual(self.feed(0, 2), [])
        self.assertEqual(self.feed(36, 8), [])
        self.assertEqual(self.feed(0, 5), [])

    def test_brief_center_does_not_switch_back_to_laptop(self):
        self.feed(0, 20)
        self.assertEqual(self.feed(36, 25), ["Phone"])
        self.assertEqual(self.feed(0, 8), [])
        self.assertEqual(self.feed(-36, 25), [])
        self.assertEqual(self.gestures.selected_device, "Phone")

    def test_intermediate_angles_keep_the_current_device(self):
        self.feed(0, 20)
        self.assertEqual(self.feed(17, 25), [])
        self.assertEqual(self.feed(36, 25), ["Phone"])
        self.assertEqual(self.feed(17, 25), [])
        self.assertEqual(self.gestures.selected_device, "Phone")

    def test_tracking_loss_cancels_pending_turn(self):
        self.feed(0, 20)
        self.feed(-35, 8)
        self.feed(None, 1)
        self.assertEqual(self.feed(-35, 8), [])
        self.assertEqual(self.feed(-35, 20), ["Phone"])

    def test_camera_gap_does_not_count_as_a_held_turn(self):
        self.feed(0, 20)
        self.feed(36, 8)
        self.assertEqual(self.feed(36, 1, interval=0.6), [])
        self.assertEqual(self.feed(36, 4), [])
        self.assertEqual(self.feed(36, 20), ["Phone"])

    def test_unstable_calibration_restarts(self):
        self.feed(0, 8)
        self.feed(20, 8)
        self.assertIsNone(self.gestures.neutral_yaw)
        self.assertEqual(self.feed(20, 10), ["Laptop"])
        self.assertEqual(self.gestures.neutral_yaw, 20)

    def test_yaw_uses_unmirrored_camera_forward_axis(self):
        matrix = np.eye(4)
        matrix[0, 2] = -0.5
        matrix[2, 2] = np.sqrt(0.75)
        self.assertAlmostEqual(yaw_from_matrix(matrix), 30)
        matrix[0, 2] = 0.5
        self.assertAlmostEqual(yaw_from_matrix(matrix), -30)
        matrix[2, 2] = -1
        self.assertIsNone(yaw_from_matrix(matrix))


if __name__ == "__main__":
    unittest.main()
