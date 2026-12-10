"""Watch the simulated system on the dashboard (S7 part 2, test tooling; D-71).

Three control test-double cameras (σ 0.5 px) → ControlNode → stand-in GalvoNodeSim on one SimClock,
paced in real time, every node with a real MonitorLink to `--monitor` (default the installation's
monitor_host, 127.0.0.1:5040). Start the monitor first, then this, then open the dashboard:

    cd src && python3 -m monitor.monitor_server          # terminal 1
    cd src && python3 -m tools.monitor_demo              # terminal 2
    browser: http://127.0.0.1:8080/

The images are rendered by the camera team's SimFrameSource (markers on the cube walls, the ball)
with the simulated laser spot drawn in; `--no-render` sends the grey placeholder instead. The
overlays are real. `--misaim S`
knocks the galvo ≈ 80 mm off S seconds after tracking starts (alarm, latch); `--cx-shift PX` makes
camera 1 announce a wrong calibration (F-VLT-38). Test tooling: uses the control tests' setup and
camera double, not for the real nodes.
"""

from __future__ import annotations

import argparse


def _renderer(scenario, camera_id: int, rig, clock):
    """The camera's view for the dashboard: SimFrameSource draws the markers and the ball (its own
    laser spot comes from the scenario, which has none here), the spot of the simulated galvo is
    drawn on top."""
    import json
    from pathlib import Path

    import cv2

    from camera.marker_map import MarkerMap
    from camera.sim_camera import ImageFaults, SimFrameSource
    from common.camera_model import CameraModel

    cfg_dir = Path(__file__).resolve().parent.parent / "config"
    profile = json.loads((cfg_dir / "camera_profile.json").read_text())
    src = SimFrameSource(scenario, camera_id, profile, clock, marker_map=MarkerMap.load(cfg_dir / "marker_map_400mm.json"),
                         faults=ImageFaults(laser_off=True), rolling_shutter=False)
    cal = scenario.calibrations[camera_id]
    model = CameraModel(cal)

    def render(t: int):
        img = src.render_at(t)
        spot = rig.spot(t)
        if spot is not None and rig.visible(spot, cal.t_mm):
            try:
                u, v = model.project(spot.position)
            except ValueError:
                return img
            cv2.circle(img, (int(round(u)), int(round(v))), 3, (255, 40, 40), -1, cv2.LINE_AA)
        return img

    return render


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="VLT: the simulated system pushing to the monitor, in real time")
    ap.add_argument("--monitor", default="127.0.0.1:5040", help="monitor_host of the laptop (host:port)")
    ap.add_argument("--seconds", type=float, default=60.0, help="length of the swing after a 3 s hold")
    ap.add_argument("--misaim", type=float, default=None, metavar="S", help="knock the galvo S s into tracking")
    ap.add_argument("--cx-shift", type=float, default=0.0, metavar="PX", help="camera 1 announces cx + PX")
    ap.add_argument("--no-render", action="store_true", help="grey placeholder images instead of rendered frames")
    args = ap.parse_args(argv)

    from common.galvo_model import GalvoModel
    from common.monitor_link import MonitorLink
    from sim.lockstep import Lockstep
    from sim.s1_world import T0_NS, build_world, held_swing
    from tests.control.helpers import control_config, setup_and_cals
    from tests.control.synthetic_cameras import noisy

    hold = 3_000_000_000
    cfg = control_config(monitor_host=args.monitor)
    setup, _ = setup_and_cals(cfg)
    sc = held_swing(setup.revision, t0_ns=T0_NS + hold, duration_s=args.seconds)
    faults = {"c1": {"announced_cx_shift_px": args.cx_shift}} if args.cx_shift else {}
    w = build_world(cfg, setup, transport="memory", scenario=sc, cameras=(0, 1, 2), camera_factory=noisy(0.5, **faults),
                    start_before_ns=hold, monitor=True)
    links = []
    for cam in w.cameras:
        cam.monitor = MonitorLink(cfg, f"camera{cam.camera_id}", w.clock, cam.session_id)
        links.append(cam.monitor)
        if not args.no_render:
            cam.render = _renderer(sc, cam.camera_id, w.rig, w.clock)
    tracking_since: list[int] = []

    def after(who, now) -> None:
        if who is not w.driver or args.misaim is None:
            return
        if not tracking_since and w.control.last.decision.mode.value == "TRACKING":
            tracking_since.append(now)
        if len(tracking_since) == 1 and now - tracking_since[0] >= args.misaim * 1e9:
            tracking_since.append(now)
            n = w.rig.truth
            w.rig.truth = GalvoModel(n.origin, n.R, n.scale, (n.offset[0] + 0.03, n.offset[1]), n.spacing,
                                     tuple(cfg.get("cube_size_mm")))
            print("monitor_demo: galvo knocked ≈ 80 mm off")

    ls = Lockstep(w.clock, w.participants(), realtime=True)
    ls.after.append(after)
    print(f"monitor_demo: pushing to {args.monitor} for {args.seconds + hold / 1e9:.0f} s — dashboard http://127.0.0.1:8080/")
    try:
        ls.run(sc.t0_ns + int(args.seconds * 1e9))
    except KeyboardInterrupt:
        pass
    finally:
        for link in links:
            link.close()
        w.close()
    print(f"monitor_demo: mode {w.control.modes.mode.value}, {w.control.counts['target_out']} targets")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
