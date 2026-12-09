"""S7 acceptance on the simulated world (S7 part 2 slice 5; NF-VLT-6, NF-VLT-7, NF-VLT-8, F-VLT-33; D-71).

Real MonitorLinks (sender processes, UDP) on every node: the laptop listening, unplugged (closed port)
or stalled (a socket nobody reads) changes no decision of the loop; the monitor traffic stays within
20 Mbit/s; both dry runs show on the monitor. Needs numpy + opencv like the control tests.
"""

import importlib.util
import json
import socket
import tempfile
import threading
import unittest

HAVE_DEPS = all(importlib.util.find_spec(m) for m in ("numpy", "cv2"))
HOLD_NS = 3_000_000_000
IMAGE_B64_MAX = 40_000                  # §11 MonitorLink: the real camera image, base64, at most


def run_world(mode: str, seconds: float = 3.0, realtime: bool = False, count=None):
    """mode: none (no MonitorLink), listening, unplugged, stalled. Every node gets a real MonitorLink
    otherwise. Returns (per-slot decisions, world)."""
    from common.monitor_link import MonitorLink
    from sim.lockstep import Lockstep
    from sim.s1_world import T0_NS, build_world, held_swing
    from tests.control.helpers import control_config, setup_and_cals
    from tests.control.synthetic_cameras import noisy

    sock, stop, reader = None, threading.Event(), None
    if mode == "none":
        cfg = control_config()
    else:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind(("127.0.0.1", 0))
        cfg = control_config(monitor_host=f"127.0.0.1:{sock.getsockname()[1]}")
        if mode == "unplugged":
            sock.close()
            sock = None
        elif mode == "listening":
            sock.settimeout(0.1)

            def read() -> None:
                while not stop.is_set():
                    try:
                        data = sock.recv(65535)
                    except socket.timeout:
                        continue
                    if count is not None:
                        count(data)
            reader = threading.Thread(target=read, daemon=True)
            reader.start()
    setup, _ = setup_and_cals(cfg)
    sc = held_swing(setup.revision, t0_ns=T0_NS + HOLD_NS, duration_s=seconds)
    w = build_world(cfg, setup, transport="memory", scenario=sc, cameras=(0, 1, 2), camera_factory=noisy(0.5),
                    start_before_ns=HOLD_NS, monitor=None if mode == "none" else True)
    links = []
    if mode != "none":
        for cam in w.cameras:
            cam.monitor = MonitorLink(cfg, f"camera{cam.camera_id}", w.clock, cam.session_id)
            links.append(cam.monitor)
    decisions = []
    ls = Lockstep(w.clock, w.participants(), realtime=realtime)
    ls.after.append(lambda who, now: decisions.append(
        (w.control.last.decision.mode.value, w.control.last.target.mirror, w.control.last.target.laser_on,
         w.control.last.target.arm_epoch)) if who is w.driver else None)
    ls.run(sc.t0_ns + int(seconds * 1e9))
    for link in links:
        link.close()
    w.close()
    stop.set()
    if reader is not None:
        reader.join(1)
    if sock is not None:
        sock.close()
    return decisions, w


@unittest.skipUnless(HAVE_DEPS, "needs numpy and opencv-python (extra 'camera')")
class LaptopChangesNothingTest(unittest.TestCase):
    def test_decisions_identical_without_unplugged_and_stalled_laptop(self) -> None:
        """NF-VLT-6/7: the loop's decisions (mode, mirror command, laser, epoch per slot) are the same with
        no MonitorLink, with the laptop listening, unplugged, or stalled."""
        base, _ = run_world("none")
        self.assertGreater(len(base), 500)
        self.assertIn("TRACKING", {d[0] for d in base})
        for mode in ("listening", "unplugged", "stalled"):
            got, w = run_world(mode)
            self.assertEqual(got, base, mode)
            self.assertEqual(w.control.monitor.dropped.get("queue_full", 0), 0, mode)


@unittest.skipUnless(HAVE_DEPS, "needs numpy and opencv-python (extra 'camera')")
class TrafficTest(unittest.TestCase):
    def test_monitor_traffic_within_20_mbit(self) -> None:
        """NF-VLT-8: everything the five nodes send to the laptop, in real time, ≤ 20 Mbit/s. The test-double
        images are tiny, so each image is counted at the 40 kB base64 maximum of a real camera image."""
        sizes: dict[str, int] = {}

        def count(data: bytes) -> None:
            msg = json.loads(data)
            kind = msg.get("kind", msg.get("type"))
            if kind == "image":
                sizes["image_count"] = sizes.get("image_count", 0) + 1
                sizes["image_worst"] = sizes.get("image_worst", 0) + len(data) - len(msg["payload"]["jpeg_b64"]) \
                    + IMAGE_B64_MAX
            else:
                sizes[kind] = sizes.get(kind, 0) + len(data)

        seconds = 2.0
        run_world("listening", seconds=seconds, realtime=True, count=count)
        total_s = seconds + HOLD_NS / 1e9
        mbit = sum(v for k, v in sizes.items() if k != "image_count") * 8 / total_s / 1e6
        print(f"\nmonitor traffic {mbit:.2f} Mbit/s over {total_s:.0f} s: "
              + ", ".join(f"{k} {v * 8 / total_s / 1e6:.2f}" for k, v in sorted(sizes.items()) if k != "image_count"))
        self.assertGreater(sizes.get("image_count", 0), 3 * 5 * total_s * 0.8)          # 5 Hz per camera arrived
        self.assertLessEqual(mbit, 20.0)


@unittest.skipUnless(HAVE_DEPS, "needs numpy and opencv-python (extra 'camera')")
class DryRunOnMonitorTest(unittest.TestCase):
    def test_both_dry_runs_shown(self) -> None:
        """F-VLT-33: a dry run tracks and is shown as such; the laser is never on."""
        from tests.monitor.test_world_to_monitor import watched_world
        for dry, shown in (("laser_disabled", "dry_run_laser"), ("galvo_disabled", "dry_run_galvo")):
            with tempfile.TemporaryDirectory() as tmp:
                server, w = watched_world(tmp, seconds=3.0, config={"dry_run": dry})
                view = server.view(w.clock.mono())
                server.close()
            s = view["nodes"]["control"]["latest"]["status"]
            self.assertEqual((s["configuration"], s["mode"]), (shown, "TRACKING"), dry)
            self.assertFalse(s["laser_request"], dry)
            self.assertFalse(view["nodes"]["galvo"]["latest"]["status"]["laser_on"], dry)
            self.assertNotIn("laser_without_request", view["incident_counts"], dry)
