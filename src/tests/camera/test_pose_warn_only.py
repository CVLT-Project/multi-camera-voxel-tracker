"""Test branch only: debug_pose_check_warn_only keeps the calibration after a failed pose check."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

SRC_DIR = Path(__file__).resolve().parents[2]
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from camera.camera_node import CameraNode  # noqa: E402


def _node(warn_only: bool) -> SimpleNamespace:
    events: list[tuple[str, dict]] = []
    return SimpleNamespace(camera_id=0, calibrated=True, pose_ok=True, last_pose_error_px=0.0,
                           _moved_latched=False, _pose_warn_only=warn_only, events=events,
                           _record_event=lambda kind, **f: events.append((kind, f)))


class PoseWarnOnlyTests(unittest.TestCase):
    def test_failed_check_is_reported_but_ignored(self) -> None:
        n = _node(True)
        self.assertFalse(CameraNode._apply_pose_result(n, False, 9.5))
        self.assertTrue(n.calibrated)
        self.assertFalse(n._moved_latched)
        self.assertFalse(n.pose_ok)
        self.assertEqual(n.events[0][0], "camera_moved")
        self.assertTrue(n.events[0][1]["ignored"])

    def test_without_the_key_the_camera_drops_its_calibration(self) -> None:
        n = _node(False)
        CameraNode._apply_pose_result(n, False, 9.5)
        self.assertFalse(n.calibrated)
        self.assertTrue(n._moved_latched)
        self.assertNotIn("ignored", n.events[0][1])


if __name__ == "__main__":
    unittest.main()
