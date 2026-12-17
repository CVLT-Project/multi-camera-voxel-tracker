"""Galvo scan and arming check (GalvoCalibration) — 20-concept.v8.md §11, F-VLT-13/31/42, NF-VLT-32.

Produces the mirror command of every SCAN and CHECK target and decides the outcome (D-45, D-46).

Galvo scan, by phase:
- SEARCH: start at the stored model's command for the cube centre, or at (0, 0) without one. While
  no spot is located by ≥ 2 cameras, step outward on a square spiral (`galvo_search_step`) within
  `galvo_limits`, one point per `SEARCH_DWELL_NS`. Fails after `galvo_search_max_s` (F-VLT-42
  exception; `searching()` tells EffectSupervisor to hold the watchdog).
- RESPONSE: the found command and one small step per axis give the local response (spot motion per
  command, sign included) — the steering Jacobian until a model exists.
- STEER: closed-loop to the §11.5 grid (3 × 3 on the floor and the far x and y walls), nearest
  target first. Each move is c ← c + Δc with Δc = model.command(target) − model.command(spot) once
  a model exists, else the least-squares step through the Jacobian (Broyden-updated after each
  move). A target is reached within `REACHED_MM` or after `MAX_ITERATIONS` (used where it landed);
  a target whose beam would pass the ball (radius + `BALL_MARGIN_MM`) is skipped.
- FIT: `GalvoModel.initial` as soon as ≥ 6 measurements lie on ≥ 2 planes, refit after every
  target, final fit at the end. Every measurement is a fit point (the command sent and the spot).
  Accepted if RMS ≤ `galvo_fit_max_residual_mm`, ≥ `MIN_TARGETS` targets reached, floor and both
  walls covered, and the cube's command envelope inside `galvo_limits` (F-VLT-9). ≤ 60 s.

A measurement is the mean of `MEAN_FRAMES` spots located by ≥ 2 cameras, each exposed after
t_place + `galvo_settle_ms` of the current command with the laser reported on, and not on or near
the ball. A measurement not complete within `MEASURE_TIMEOUT_NS` is lost.

Arming check: the 3 points of §11.5 through the current model, a point whose beam would pass the
ball is replaced by the nearest grid point on the same panel; ≤ 250 ms each (first located spot
after settle), each spot within `CHECK_TOLERANCE_MM`, ≤ 1 s in total. The outcome reports every
point's offset; in the configuration *aiming measurement* (v11, ADR-VLT-029) an offset above the
tolerance does not fail the check — an unmeasured point still does.
"""

from __future__ import annotations

import math
from enum import Enum
from typing import NamedTuple

import numpy as np

from common.config import Config
from common.galvo_model import GalvoModel
from common.types import Mm, Ns, Vec3
from common.geometry import CubeGeometry

MS = 1_000_000
SEARCH_DWELL_NS = 50 * MS          # per spiral point: lead + settle + latency + ≥ 1 frame
MEASURE_TIMEOUT_NS = 150 * MS
MEAN_FRAMES = 3
RESPONSE_STEP_FRACTION = 0.5       # response step = this × galvo_search_step
MAX_STEP = 0.15                    # largest command change per steering move
REACHED_MM = 10.0
MAX_ITERATIONS = 6
BALL_MARGIN_MM = 10.0
MIN_TARGETS = 18
PLANE_MM = 5.0                     # a spot within this of a panel plane lies on that panel
SCAN_MAX_NS = 60_000 * MS
CHECK_POINT_NS = 250 * MS
CHECK_TOTAL_NS = 1_000 * MS
CHECK_TOLERANCE_MM = 5.0

GRID = (20.0, 200.0, 380.0)
CHECK_POINTS: tuple[Vec3, ...] = ((380.0, 200.0, 0.0), (400.0, 200.0, 380.0), (380.0, 400.0, 200.0))


class ScanOutcome(NamedTuple):
    ok: bool
    reason: str | None
    model: GalvoModel | None
    residual_mm: Mm | None
    check_offsets_mm: tuple[Mm | None, ...] = ()     # v11: arming check only, None = not measured


class ScanPhase(Enum):
    IDLE = "IDLE"
    SEARCH = "SEARCH"
    RESPONSE = "RESPONSE"
    STEER = "STEER"
    CHECK = "CHECK"


def grid_points(size: Vec3) -> list[Vec3]:
    sx, sy, _ = size
    g = GRID
    pts = [(u, v, 0.0) for u in g for v in g]
    pts += [(sx, u, v) for u in g for v in g]
    pts += [(u, sy, v) for u in g for v in g]
    return pts


def spiral(n: int) -> list[tuple[int, int]]:
    """The first n cells of a square spiral around (0, 0)."""
    out, x, y, dx, dy, leg, i = [(0, 0)], 0, 0, 1, 0, 1, 0
    while len(out) < n:
        for _ in range(2):
            for _ in range(leg):
                x, y = x + dx, y + dy
                out.append((x, y))
            dx, dy = -dy, dx
        leg += 1
        i += 1
    return out[:n]


class GalvoCalibration:
    def __init__(self, config: Config, cube: CubeGeometry, current: GalvoModel | None) -> None:
        self.cube = cube
        self.size: Vec3 = tuple(cube.size)                               # type: ignore[assignment]
        self.current = current
        self._limits = config.get("galvo_limits")
        self._spacing = config.get("galvo_mirror_spacing_mm")
        self._search_ns = int(config.get("galvo_search_max_s") * 1e9)
        self._step = config.get("galvo_search_step")
        # Search spiral: at most this many points per scan. The cells are built once here: building and
        # filtering them in start_scan took 12 ms (44 ms the first time) on the control Pi and delayed
        # that slot's target past its expiry, which the galvo reports as a timeout (SAFE).
        self._spiral_n = int(self._search_ns // SEARCH_DWELL_NS) + 1
        self._spiral_cells = spiral(4 * self._spiral_n)
        self._settle_ns = int(config.get("galvo_settle_ms") * MS)
        self._lead_ns = int(config.get("placement_lead_ms") * MS)
        self._max_rms = config.get("galvo_fit_max_residual_mm")
        self._radius = config.get("ball_radius_mm")
        self._measuring = bool(config.get("aiming_measurement"))         # v11, ADR-VLT-029
        self.phase = ScanPhase.IDLE
        self._reset()

    # -- state -------------------------------------------------------------------------------
    def _reset(self) -> None:
        self._cmd: tuple[float, float] | None = None
        self._t_cmd: Ns = 0
        self._frames: list[np.ndarray] = []
        self._last_t_spot: Ns | None = None
        self.points: list[tuple[tuple[float, float], Vec3]] = []          # every measurement
        self.reached: list[Vec3] = []                                     # where each target landed
        self.model: GalvoModel | None = None
        self.rms: Mm | None = None
        self._J: np.ndarray | None = None
        self._target: Vec3 | None = None
        self._pending_next = False
        self._outcome: ScanOutcome | None = None

    def _limit(self, c: tuple[float, float]) -> tuple[float, float]:
        x0, x1, y0, y1 = self._limits
        return min(max(c[0], x0), x1), min(max(c[1], y0), y1)

    def _next_spiral_point(self) -> tuple[float, float] | None:
        """The next spiral point around _c0 that lies inside the galvo limits (None when exhausted)."""
        cells = self._spiral_cells
        while self._spiral_cell + 1 < len(cells):
            self._spiral_cell += 1
            i, j = cells[self._spiral_cell]
            c = (self._c0[0] + i * self._step, self._c0[1] + j * self._step)
            if self._inside_limits(c):
                return c
        return None

    def _inside_limits(self, c: tuple[float, float]) -> bool:
        x0, x1, y0, y1 = self._limits
        return x0 <= c[0] <= x1 and y0 <= c[1] <= y1

    def _set(self, t: Ns, c: tuple[float, float]) -> None:
        self._cmd, self._t_cmd, self._frames = self._limit(c), t, []

    @property
    def command(self) -> tuple[float, float] | None:
        """The mirror command currently requested (None when idle)."""
        return self._cmd if self.phase is not ScanPhase.IDLE else None

    def searching(self) -> bool:
        return self.phase is ScanPhase.SEARCH

    def abort(self) -> None:
        self.phase = ScanPhase.IDLE
        self._cmd = None

    # -- start -------------------------------------------------------------------------------
    def start_scan(self, t: Ns) -> None:
        self._reset()
        self.phase = ScanPhase.SEARCH
        self._t_start = t
        centre = (self.size[0] / 2, self.size[1] / 2, self.size[2] / 2)
        self._c0 = self.current.command(centre) if self.current is not None else (0.0, 0.0)
        # the first _spiral_n spiral points inside the limits, taken one at a time (_next_spiral_point)
        self._spiral_cell, self._spiral_i = -1, 0
        first = self._next_spiral_point()
        self._set(t, first if first is not None else self._c0)

    def start_check(self, t: Ns, ball: Vec3 | None) -> None:
        self._reset()
        self.phase = ScanPhase.CHECK
        self._t_start = t
        self.model = self.current
        if self.model is None:
            self._outcome = ScanOutcome(False, "no_galvo_calibration", None, None)
            return
        grid = grid_points(self.size)
        self._check_targets = []
        for p in CHECK_POINTS:
            if self._beam_hits_ball(p, ball):
                panel = self._panel(p)
                alt = sorted((q for q in grid if self._panel(q) == panel and not self._beam_hits_ball(q, ball)),
                             key=lambda q: math.dist(p, q))
                if not alt:
                    continue
                p = alt[0]
            self._check_targets.append(p)
        self._check_i, self._check_err = 0, 0.0
        self._check_offsets: list[Mm] = []
        if self._check_targets:
            self._set(t, self.model.command(self._check_targets[0]))

    # -- helpers -----------------------------------------------------------------------------
    def _panel(self, p: Vec3) -> str | None:
        if abs(p[2]) <= PLANE_MM:
            return "floor"
        if abs(p[0] - self.size[0]) <= PLANE_MM:
            return "wall_x"
        if abs(p[1] - self.size[1]) <= PLANE_MM:
            return "wall_y"
        return None

    def _beam_hits_ball(self, p: Vec3, ball: Vec3 | None) -> bool:
        m = self.model or self.current
        if ball is None or m is None:
            return False
        ray = m.beam(*m.command(p))
        to_p = np.asarray(p) - np.asarray(ray.origin)
        to_b = np.asarray(ball) - np.asarray(ray.origin)
        if float(to_b @ np.asarray(ray.direction)) > float(to_p @ np.asarray(ray.direction)) + self._radius:
            return False                                                   # ball behind the target
        return GalvoModel.line_distance(ray, ball) <= self._radius + BALL_MARGIN_MM

    def _frame(self, t_spot: Ns | None, spot: Vec3 | None, cams: int, ball: Vec3 | None, laser_on: bool) -> None:
        """Collect one spot frame for the current command."""
        if spot is None or t_spot is None or cams < 2 or not laser_on:
            return
        if t_spot < self._t_cmd + self._lead_ns + self._settle_ns or t_spot == self._last_t_spot:
            return
        if ball is not None and math.dist(spot, ball) <= self._radius + BALL_MARGIN_MM:
            return
        self._last_t_spot = t_spot
        self._frames.append(np.asarray(spot, float))

    def _measured(self, n: int = MEAN_FRAMES) -> Vec3 | None:
        if len(self._frames) < n:
            return None
        p = np.mean(self._frames[:n], axis=0)
        return float(p[0]), float(p[1]), float(p[2])

    def _planes(self) -> int:
        return len({self._panel(p) for _, p in self.points} - {None})

    def _refit(self, iterations: int = 20) -> None:
        """Fit from a fresh DLT start and from the previous model; keep the better (a fit started from
        an early model of few points can drift into a degenerate far-away galvo)."""
        if len(self.points) < 6 or self._planes() < 2:
            return
        best: tuple[GalvoModel, Mm] | None = None
        starts: list[GalvoModel] = []
        try:
            starts.append(GalvoModel.initial(self.points, self._spacing, self.size))
        except (ValueError, np.linalg.LinAlgError):
            pass
        if self.model is not None:
            starts.append(self.model)
        for start in starts:
            try:
                m, r = GalvoModel.fit(self.points, start, iterations=iterations)
            except (ValueError, np.linalg.LinAlgError):
                continue
            if math.isfinite(r) and (best is None or r < best[1]):
                best = (m, r)
        if best is not None:
            self.model, self.rms = best

    def _record(self, spot: Vec3) -> None:
        assert self._cmd is not None
        self.points.append((self._cmd, spot))

    def _fail(self, reason: str) -> tuple[None, ScanOutcome]:
        offsets = self._offsets() if self.phase is ScanPhase.CHECK else ()
        self.phase, self._cmd = ScanPhase.IDLE, None
        return None, ScanOutcome(False, reason, self.model, self.rms, offsets)

    def _offsets(self) -> tuple[Mm | None, ...]:
        """Offset of every check point; None for the points not measured."""
        return tuple(self._check_offsets) + (None,) * (len(self._check_targets) - len(self._check_offsets))

    # -- step --------------------------------------------------------------------------------
    def step(self, t: Ns, spot: Vec3 | None, spot_cameras: int, t_spot: Ns | None, ball: Vec3 | None,
             laser_on: bool) -> tuple[tuple[float, float] | None, ScanOutcome | None]:
        """Next mirror command (laser on), and the outcome once finished."""
        if self.phase is ScanPhase.IDLE:
            return None, None
        if self.phase is ScanPhase.CHECK:
            return self._step_check(t, spot, spot_cameras, t_spot, ball, laser_on)
        if t - self._t_start > SCAN_MAX_NS:
            return self._fail("scan_timeout")
        self._frame(t_spot, spot, spot_cameras, ball, laser_on)
        if self.phase is ScanPhase.SEARCH:
            return self._step_search(t)
        if self.phase is ScanPhase.RESPONSE:
            return self._step_response(t)
        return self._step_steer(t, ball)

    def _step_search(self, t: Ns) -> tuple[tuple[float, float] | None, ScanOutcome | None]:
        if self._frames:                                                  # located: measure it properly
            self.phase, self._resp, self._resp_c0, self._resp_flipped = ScanPhase.RESPONSE, [], self._cmd, False
            return self._cmd, None
        if t - self._t_start >= self._search_ns:
            return self._fail("search_timeout")
        if t - self._t_cmd >= SEARCH_DWELL_NS:
            self._spiral_i += 1
            c = self._next_spiral_point() if self._spiral_i < self._spiral_n else None
            if c is None:
                return self._fail("search_timeout")
            self._set(t, c)
        return self._cmd, None

    def _response_cmd(self, axis: int, sign: float) -> tuple[float, float]:
        c = list(self._resp_c0)
        c[axis] += sign * self._step * RESPONSE_STEP_FRACTION
        return c[0], c[1]

    def _step_response(self, t: Ns) -> tuple[tuple[float, float] | None, ScanOutcome | None]:
        """Found command, then one small step per axis; a step that loses the spot (found at an edge)
        is tried once in the other direction."""
        m = self._measured()
        if m is None:
            if t - self._t_cmd <= MEASURE_TIMEOUT_NS:
                return self._cmd, None
            if self._resp and not self._resp_flipped:
                self._resp_flipped = True
                self._set(t, self._response_cmd(len(self._resp) - 1, -1.0))
                return self._cmd, None
            return self._fail("spot_lost")
        self._record(m)
        self._resp.append((self._cmd, np.asarray(m)))
        if len(self._resp) < 3:
            self._resp_flipped = False
            self._set(t, self._response_cmd(len(self._resp) - 1, 1.0))
            return self._cmd, None
        (c0, s0), (c1, s1), (c2, s2) = self._resp
        self._J = np.column_stack([(s1 - s0) / (c1[0] - c0[0]), (s2 - s0) / (c2[1] - c0[1])])
        self._spot_now, self._cmd_good = m, self._cmd
        self._targets = grid_points(self.size)
        self.phase = ScanPhase.STEER
        self._next_target(t)
        return self._cmd, None

    def _next_target(self, t: Ns, ball: Vec3 | None = None) -> None:
        """Pick the nearest remaining target and make the first move towards it."""
        while self._targets:
            self._targets.sort(key=lambda q: math.dist(q, self._spot_now))
            p = self._targets.pop(0)
            if self._beam_hits_ball(p, ball):
                continue
            self._target, self._iter = p, 0
            self._move(t)
            return
        self._target = None

    def _move(self, t: Ns) -> None:
        assert self._cmd_good is not None
        if self.model is not None:
            a, b = self.model.command(self._target, clip=False), self.model.command(self._spot_now, clip=False)
            d = np.array([a[0] - b[0], a[1] - b[1]])
        else:
            d, *_ = np.linalg.lstsq(self._J, np.asarray(self._target) - np.asarray(self._spot_now), rcond=None)
        n = float(np.linalg.norm(d))
        if n > MAX_STEP:
            d *= MAX_STEP / n
        self._iter += 1
        self._set(t, (self._cmd_good[0] + float(d[0]), self._cmd_good[1] + float(d[1])))

    def _step_steer(self, t: Ns, ball: Vec3 | None) -> tuple[tuple[float, float] | None, ScanOutcome | None]:
        if self._target is None and not self._pending_next:
            return self._finish()
        m = self._measured()
        if m is None:
            if t - self._t_cmd <= MEASURE_TIMEOUT_NS:
                return self._cmd, None
            if self._pending_next:                                        # not even the last good one
                return self._fail("spot_lost")
            # lost (edge, occlusion, beyond the limits): back to the last good command, drop this target
            self._set(t, self._cmd_good)
            self._target = None
            self._pending_next = True
            return self._cmd, None
        self._record(m)
        if self._pending_next:                         # re-acquired after a loss
            self._pending_next = False
            self._spot_now = m
            self._next_target(t, ball)
            return (self._cmd, None) if self._target is not None else self._finish()
        if self._J is not None and self.model is None:                    # Broyden update of the response
            dc = np.asarray(self._cmd) - np.asarray(self._cmd_good)
            ds = np.asarray(m) - np.asarray(self._spot_now)
            if float(dc @ dc) > 1e-12:
                self._J = self._J + np.outer(ds - self._J @ dc, dc) / float(dc @ dc)
        self._spot_now, self._cmd_good = m, self._cmd
        if math.dist(m, self._target) <= REACHED_MM or self._iter >= MAX_ITERATIONS:
            self.reached.append(m)
            self._refit()
            self._next_target(t, ball)
            if self._target is None:
                return self._finish()
        else:
            self._move(t)
        return self._cmd, None

    def _finish(self) -> tuple[None, ScanOutcome]:
        self._refit(iterations=50)
        if self.model is None or self.rms is None:
            return self._fail("no_model")
        if self.rms > self._max_rms:
            return self._fail("residual")
        if len(self.reached) < MIN_TARGETS:
            return self._fail("too_few_points")
        if not {"floor", "wall_x", "wall_y"} <= {self._panel(p) for p in self.reached}:
            return self._fail("panels")
        x0, x1, y0, y1 = self.model.envelope
        if not (self._inside_limits((x0, y0)) and self._inside_limits((x1, y1))):
            return self._fail("envelope_outside_limits")
        self.phase, self._cmd = ScanPhase.IDLE, None
        self.current = self.model
        return None, ScanOutcome(True, None, self.model, self.rms)

    # -- arming check ------------------------------------------------------------------------
    def _step_check(self, t: Ns, spot: Vec3 | None, cams: int, t_spot: Ns | None, ball: Vec3 | None,
                    laser_on: bool) -> tuple[tuple[float, float] | None, ScanOutcome | None]:
        if self._outcome is not None:
            out, self._outcome = self._outcome, None
            self.phase = ScanPhase.IDLE
            return None, out
        if not self._check_targets:
            return self._fail("check_hidden")
        if t - self._t_start > CHECK_TOTAL_NS:
            return self._fail("check_timeout")
        self._frame(t_spot, spot, cams, ball, laser_on)
        m = self._measured(1)
        if m is None:
            if t - self._t_cmd > CHECK_POINT_NS:
                return self._fail("check_no_spot")
            return self._cmd, None
        p = self._check_targets[self._check_i]
        err = math.dist(m, p)
        self._check_err = max(self._check_err, err)
        self._check_offsets.append(err)
        if err > CHECK_TOLERANCE_MM and not self._measuring:
            return self._fail("check_error")
        self._check_i += 1
        if self._check_i >= len(self._check_targets):
            self.phase, self._cmd = ScanPhase.IDLE, None
            return None, ScanOutcome(True, None, self.model, self._check_err, self._offsets())
        assert self.model is not None
        self._set(t, self.model.command(self._check_targets[self._check_i]))
        return self._cmd, None
