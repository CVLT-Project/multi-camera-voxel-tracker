"""The effect of the actuator (EffectSupervisor).

20-concept.v7.md §11 control/effect_supervisor.py; F-VLT-6, F-VLT-7 (hit), F-VLT-16, F-VLT-26,
F-VLT-42; ADR-VLT-005/018/019; T3, T6 and the fault reaction *no measurable spot* of §11.2.

Per slot, from the usable observations and the fused ball:
- spot in 3D: the near intersection of a camera's spot ray with the ball sphere when the spot
  lies inside that camera's ball disc (mean over such cameras), else triangulated from ≥ 2 cameras
  that see it off the ball; otherwise unmeasurable (F-VLT-6);
- aiming error: distance from the fused ball centre to the line galvo origin → spot (never 0 for
  "unmeasurable": None);
- hit (F-VLT-7): some camera's observation within one frame period of the update time shows ball
  and spot with the spot inside the ball disc;
- alarms: `spot_while_laser_off` (F-VLT-16, any mode), `spot_outside_cube` (while armed, T3),
  `aiming_error` (> limit for the persistence time while tracking with the laser on, T6) — in the
  configuration *aiming measurement* (v11, ADR-VLT-029) T6 is no alarm: `aim_exceeded_ms` reports it;
- the optical-effect watchdog (F-VLT-42) on the local monotonic clock, sticky until the laser is off.

This module only decides; ModeMachine turns an alarm or an expiry into laser off and SAFE.
"""

from __future__ import annotations

import math
from typing import Any, NamedTuple

from common.camera_model import CameraModel, Ray
from common.config import Config
from common.galvo_model import GalvoModel
from common.geometry import CubeGeometry
from common.messages import GalvoStatus, Observation
from common.types import Mm, MonoNs, Ns, Vec3
from control.mode_machine import Mode
from control.plain_camera import PlainCameras
from control.triangulator import Fix, _intersect

FRAME_PERIOD_NS = 12_500_000              # one frame period at the profile minimum of 80 fps (F-VLT-7/16)

ARMED_MODES = (Mode.TRACKING,)
SCAN_MODES = (Mode.CALIBRATING_GALVO, Mode.ARMING_CHECK)


class Effect(NamedTuple):
    spot: Vec3 | None
    aiming_error_mm: Mm | None
    hit: bool
    alarm: str | None
    watchdog_expired: bool
    spot_cameras: int = 0                  # cameras that located the spot (GalvoCalibration, v8)
    t_spot: Ns | None = None               # newest exposure used for the spot
    aim_exceeded_ms: float | None = None   # v11: time above the T6 limit in the current episode


def _inside_disc(o: Observation) -> bool:
    if o.ball is None or o.spot is None:
        return False
    return math.hypot(o.spot.u - o.ball.u, o.spot.v - o.ball.v) <= o.ball.radius_px


class EffectSupervisor:
    def __init__(self, config: Config, cameras: dict[int, CameraModel], galvo: GalvoModel | None, cube: CubeGeometry,
                 clock: Any) -> None:
        self.cameras = cameras                      # shared with the Triangulator (updated on new calibrations)
        self._plain = PlainCameras(cameras)         # plain-float rays (Pi timing, 2026-12-15)
        self.galvo = galvo
        self.cube = cube
        self.clock = clock
        self._radius = float(config.get("ball_radius_mm"))
        self._outside_mm = float(config.get("spot_outside_cube_mm"))
        self._off_delay_ns = int(config.get("laser_switch_off_delay_ms") * 1e6)
        self._aim_limit_mm = float(config.get("aiming_error_max_mm"))                  # F-VLT-26 (v8 keys, D-73)
        self._aim_persist_ns = int(config.get("aiming_error_persist_ms") * 1_000_000)
        self._watchdog_ns = int(config.get("effect_watchdog_ms") * 1_000_000)          # F-VLT-42
        self._measuring = bool(config.get("aiming_measurement"))                       # v11, ADR-VLT-029
        self.laser_on = False
        self._t_laser_change: Ns | None = None
        self._origin_mono: MonoNs | None = None     # watchdog origin (local monotonic)
        self._expired = False
        self._aim_since: Ns | None = None           # exposure of the first frame above the limit
        self.watchdog_origin_ns: Ns | None = None   # shared-clock origin, for the event details
        self._searching = False

    # ---- inputs --------------------------------------------------------------------------
    def _to_mono(self, t: Ns) -> MonoNs:
        """Shared-clock time → local monotonic, converted now (at reception)."""
        return self.clock.mono() - (self.clock.now() - t)

    def laser_state(self, status: GalvoStatus) -> None:
        """Actual laser state from the galvo node (F-VLT-25)."""
        was_on = self.laser_on
        self.laser_on = bool(status.laser_on)
        self._t_laser_change = status.t_laser_change_ns
        if self.laser_on and not was_on:            # first laser-on placement starts the watchdog
            self._origin_mono = self._to_mono(status.t_laser_change_ns)
            self.watchdog_origin_ns = status.t_laser_change_ns
            self._expired = False
        elif not self.laser_on:
            self._origin_mono, self._expired, self._aim_since = None, False, None

    # ---- per slot ------------------------------------------------------------------------
    def _spot(self, usable: dict[int, Observation], ball: Fix | None) -> tuple[Vec3 | None, int, Ns | None]:
        """3D spot, number of cameras that located it, newest exposure used."""
        on_ball, off_o, off_d, t_used = [], [], [], []
        for cid, o in usable.items():
            if o.spot is None:
                continue
            cam = self._plain.get(cid)
            if cam is None:
                continue
            origin, direction = cam.ray(o.spot.u, o.spot.v)
            if _inside_disc(o):
                if ball is not None:
                    p = CameraModel.near_sphere_hit(Ray(origin, direction), ball.position, self._radius)
                    if p is not None:
                        on_ball.append(p)
                        t_used.append(o.t_exposure_ns)
            else:
                off_o.append(origin)
                off_d.append(direction)
                t_used.append(o.t_exposure_ns)
        if on_ball:
            n = len(on_ball)
            p = (sum(q[0] for q in on_ball) / n, sum(q[1] for q in on_ball) / n, sum(q[2] for q in on_ball) / n)
            return p, n, max(t_used)
        if len(off_o) >= 2:
            p = _intersect(list(zip(off_o, off_d)))
            if p is not None:
                return p, len(off_o), max(t_used)
        return None, 0, None

    def _near_ball(self, spot: Vec3, ball: Fix | None) -> bool:
        """Scan/check: a spot on or next to the ball does not count (radius + 10 mm, as GalvoCalibration)."""
        return ball is not None and math.dist(spot, ball.position) <= self._radius + 10.0

    def _hit(self, usable: dict[int, Observation], t_update: Ns) -> bool:
        return any(abs(o.t_exposure_ns - t_update) <= FRAME_PERIOD_NS and _inside_disc(o) for o in usable.values())

    def _spot_while_off(self, usable: dict[int, Observation]) -> bool:
        if self.laser_on or self._t_laser_change is None:
            return False
        limit = self._t_laser_change + self._off_delay_ns + FRAME_PERIOD_NS
        return any(o.spot is not None and o.t_exposure_ns - o.exposure_us * 500 > limit for o in usable.values())

    def evaluate(self, usable: dict[int, Observation], ball: Fix | None, mode: Mode,
                 searching: bool = False) -> Effect:
        """`searching`: GalvoCalibration.searching() — the F-VLT-42 search exception (v8): the watchdog
        does not run; it starts at the first located spot, at the latest when the search ends."""
        spot, n_spot, t_spot = self._spot(usable, ball)
        err: Mm | None = None
        if spot is not None and ball is not None and self.galvo is not None and spot != self.galvo.origin:
            err = CubeGeometry.point_line_distance(ball.position, self.galvo.origin, spot)
        t_update = ball.t_fuse if ball is not None else max((o.t_exposure_ns for o in usable.values()), default=0)
        hit = ball is not None and self._hit(usable, t_update)

        tracking_on = mode in ARMED_MODES and self.laser_on
        # watchdog (F-VLT-42): a valid measurement moves the origin to its exposure
        if searching and self.laser_on:
            self._origin_mono, self.watchdog_origin_ns = None, None
        elif self._searching and self.laser_on and self._origin_mono is None:
            self._origin_mono, self.watchdog_origin_ns = self.clock.mono(), self.clock.now()
        self._searching = searching
        if self.laser_on and not self._expired and not searching:
            valid = (err is not None) if mode in ARMED_MODES else (
                mode in SCAN_MODES and spot is not None and n_spot >= 2 and not self._near_ball(spot, ball))
            if valid and t_spot is not None:
                m = self._to_mono(t_spot)
                if self._origin_mono is None or m > self._origin_mono:
                    self._origin_mono, self.watchdog_origin_ns = m, t_spot
            if self._origin_mono is not None and self.clock.mono() - self._origin_mono > self._watchdog_ns:
                self._expired = True

        # T6 persistence (F-VLT-26): only while the ball is tracked and the laser is on
        if not tracking_on or ball is None:
            self._aim_since = None
        elif err is not None and t_spot is not None:
            if err > self._aim_limit_mm:
                if self._aim_since is None:
                    self._aim_since = t_spot
            else:
                self._aim_since = None               # a measured error ≤ limit ends the episode

        aim_ns = None if self._aim_since is None else self.clock.now() - self._aim_since
        alarm: str | None = None
        if self._spot_while_off(usable):
            alarm = "spot_while_laser_off"           # F-VLT-16
        elif mode in ARMED_MODES and spot is not None and self.cube.outside_distance(spot) > self._outside_mm:
            alarm = "spot_outside_cube"               # F-VLT-26, T3
        elif aim_ns is not None and aim_ns >= self._aim_persist_ns and not self._measuring:
            alarm = "aiming_error"                    # F-VLT-26, T6
        return Effect(spot, err, hit, alarm, self._expired, n_spot, t_spot, None if aim_ns is None else aim_ns / 1e6)
