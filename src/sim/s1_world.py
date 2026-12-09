"""The S1 walking skeleton on one PC: camera(s) → ControlNode → stand-in GalvoNodeSim on one
SimClock, over loopback UDP or in-memory links (§11 *Vertical slices* S1, D-28, D-36).

Cameras come from a *camera factory*. The default drives the camera team's `CameraNodeSim`,
unchanged, for **one camera** (`CameraNodeSimDriver`): their simulator can not yet run several
cameras on one clock, and the camera team fixes that themselves (user, 2026-12-09). With one
camera the control node receives frames but stays in START (it needs two). The control tests
that need three cameras pass their own test double (`tests/control/synthetic_cameras.py`).

Used by the S1 tests, by Replay and by `control.control_node --sim`.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from common.config import Config
from common.messages import MessageCodec
from common.sequence import SequenceTracker
from common.sim_clock import SimClock
from common.types import Mm, Ns, Vec3
from common.udp_link import StateLink
from control.control_node import ControlLinks, ControlNode
from sim.camera_node_sim import CameraNodeSim, MessageFaults
from sim.galvo_node_sim import GalvoNodeSim
from sim.lockstep import MemoryNetwork, SlotDriver
from sim.scenario import Scenario

T0_NS = 1_795_432_800_000_000_000            # 2026-11-23, the Scenario default epoch
CAMERA_PHASES_NS = (0, 3_300_000, 6_700_000)  # free-running cameras, not phase-locked (§11.2)


class HeldScenario(Scenario):
    """A Scenario whose ball hangs still at its release point for `hold_s` before the release:
    the real start of a run (F-VLT-7), so the predictor meets the acceleration step at release."""

    def __init__(self, *args: Any, hold_s: float = 3.0, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.hold_ns = int(hold_s * 1e9)

    @property
    def release_ns(self) -> Ns:
        return self.t0_ns

    def ball(self, t: Ns) -> Vec3 | None:
        if self.t0_ns - self.hold_ns <= int(t) < self.t0_ns:
            return super().ball(self.t0_ns)
        return super().ball(t)


class StillScenario(Scenario):
    """The ball at rest at one position for the whole duration (F-VLT-3 resting positions)."""

    def __init__(self, position: Vec3, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.position = position

    def ball(self, t: Ns) -> Vec3 | None:
        if self.t0_ns <= int(t) <= self.t0_ns + self.duration_ns:
            return self.position
        return None


class PathScenario(Scenario):
    """Ball on an arbitrary path p(t_s) (synthetic straight line and circle of F-VLT-4)."""

    def __init__(self, path, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._path = path

    def ball(self, t: Ns) -> Vec3 | None:
        dt_s = (int(t) - self.t0_ns) / 1e9
        if dt_s < 0.0 or dt_s * 1e9 > self.duration_ns:
            return None
        return self._path(dt_s)


def held_swing(setup_revision: str, release_mm: Mm = 130.0, hold_s: float = 3.0, duration_s: float = 10.0,
               seed: int = 1, t0_ns: Ns = T0_NS) -> HeldScenario:
    base = Scenario.swing(release_mm=release_mm, duration_s=duration_s, seed=seed, t0_ns=t0_ns,
                          setup_revision=setup_revision)
    return HeldScenario(t0_ns=base.t0_ns, duration_s=duration_s, release_mm=release_mm, seed=seed,
                        calibrations=base.calibrations, hold_s=hold_s)


class CameraNodeSimDriver:
    """Drives one unchanged `CameraNodeSim` (camera team) in lockstep, one frame per step.

    `CameraNodeSim` only has a blocking `run(until)` that moves the clock it was given. So it gets
    a clock of its own, set to the shared time before each step; `run(until=now)` then sends that
    one frame (and, as `run` does, a CameraCalibration) and moves only its own clock. Known
    behaviour of the simulator, left as it is for the camera team: `t_sent_ns` lies 9.5 ms after
    the frame is sent; every call sends a calibration; several simulators on one shared clock run
    one after another (documented by an expected-failure test in `tests/control`).
    """

    def __init__(self, scenario: Scenario, camera_id: int, link: Any, world_clock: Any, setup_revision: str,
                 faults: MessageFaults | None = None, frame_rate_hz: float = 100.0, phase_ns: int = 0) -> None:
        self.clock = SimClock(t0=world_clock.now())
        self.sim = CameraNodeSim(scenario, camera_id, link, self.clock, frame_rate_hz=frame_rate_hz,
                                 faults=faults, setup_revision=setup_revision)
        self.camera_id = int(camera_id)
        self.link = link
        self._period = int(round(1e9 / frame_rate_hz))
        self._next: Ns = world_clock.now() + int(phase_ns)
        self.sent = 0

    def next_time(self) -> Ns:
        return self._next

    def step(self, now: Ns) -> None:
        if now > self.clock.now():
            self.clock.advance(now - self.clock.now())
        self.sent += self.sim.run(until=now)
        self._next = now + self._period


CameraFactory = Callable[..., Any]   # (scenario, camera_id, link, world_clock, setup_revision) -> participant


def camera_node_sim_factory(faults: dict[int, MessageFaults] | None = None, frame_rate_hz: float = 100.0) -> CameraFactory:
    faults = faults or {}

    def make(scenario: Scenario, cid: int, link: Any, clock: Any, setup_revision: str) -> CameraNodeSimDriver:
        return CameraNodeSimDriver(scenario, cid, link, clock, setup_revision, faults.get(cid), frame_rate_hz,
                                   CAMERA_PHASES_NS[cid % 3])
    return make


class NullMonitor:
    def push(self, kind: str, payload: Any) -> None:
        pass

    def close(self, timeout_s: float = 2.0) -> None:
        pass


@dataclass
class World:
    clock: SimClock
    cameras: list[Any]
    control: ControlNode
    galvo: GalvoNodeSim
    driver: SlotDriver
    scenario: Scenario
    closers: list[Any] = field(default_factory=list)
    rig: Any = None                                         # sim.laser_rig.LaserRig (v8)

    def participants(self) -> list[Any]:
        return [*self.cameras, self.galvo, self.driver]      # senders first (D-28)

    def close(self) -> None:
        for c in self.closers:
            c.close()


def build_world(config: Config, setup: Any, transport: str = "memory", scenario: Scenario | None = None,
                cameras: tuple[int, ...] = (0,), camera_factory: CameraFactory | None = None,
                start_before_ns: int = 0, monitor: Any = None, log: Any = None,
                log_dir: Path | None = None, galvo_model: Any = "nominal", galvo_truth: Any = None,
                galvo_calibration_path: Path | None = None, recorder: Any = None) -> World:
    """`cameras`: camera IDs to simulate; `camera_factory`: builds each camera participant (default:
    the camera team's CameraNodeSim, one camera). `start_before_ns`: the clock starts this long
    before the scenario's t0 (hold, warm-up). `monitor`: a MonitorLink-like object, True for a real
    MonitorLink from the config, None for none; with a real MonitorLink the galvo stand-in gets one too
    (its own session, S7 part 2), otherwise set `world.galvo.monitor` yourself.
    v8 (block 4): a LaserRig puts the spot of the physical galvo (`galvo_truth`, default the nominal
    installation) into every camera that takes one (`spot_source`); the control node starts with
    `galvo_model` ("nominal" = the true one as if a scan had run, None = no calibration: it scans)."""
    clock = SimClock(t0=(scenario.t0_ns if scenario is not None else T0_NS) - int(start_before_ns),
                     sync_limit_ns=int(config.get("clock_sync_limit_ms") * 1e6))
    if scenario is None:
        scenario = held_swing(setup.revision, t0_ns=clock.now() + 3_000_000_000)
    camera_factory = camera_factory or camera_node_sim_factory()
    closers: list[Any] = []
    session_id = secrets.token_hex(16)

    if transport == "memory":
        net = MemoryNetwork()
        cam_seq = SequenceTracker()
        obs_addr, cal_addr = ("control", 5010), ("control", 5011)
        st_addr, tgt_addr = ("control", 5030), ("galvo", 5020)
        links = ControlLinks(net.link(obs_addr, {}, cam_seq), net.link(cal_addr, {}, cam_seq),
                             net.link(st_addr, {"target": tgt_addr}))
        galvo_link = net.link(tgt_addr, {"galvo_status": st_addr})
        cam_link = lambda: net.link(("camera", len(net.queues)), {"observation": obs_addr, "calibration": cal_addr})  # noqa: E731
    elif transport == "udp":
        codec, cam_seq = MessageCodec(), SequenceTracker()
        obs = StateLink(("127.0.0.1", 0), {}, codec, cam_seq)
        cal = StateLink(("127.0.0.1", 0), {}, codec, cam_seq)
        st = StateLink(("127.0.0.1", 0), {}, codec, SequenceTracker())
        galvo_link = StateLink(("127.0.0.1", 0), {"galvo_status": st.local_addr}, MessageCodec(), SequenceTracker())
        st._peers["target"] = galvo_link.local_addr                  # noqa: SLF001 — wiring after binding
        links = ControlLinks(obs, cal, st)
        closers += [obs, cal, st, galvo_link]

        def cam_link() -> StateLink:
            link = StateLink(("127.0.0.1", 0), {"observation": obs.local_addr, "calibration": cal.local_addr},
                             MessageCodec(), SequenceTracker())
            closers.append(link)
            return link
    else:
        raise ValueError(f"transport must be 'memory' or 'udp': {transport}")

    real_monitor = monitor is True
    if real_monitor:
        from common.monitor_link import MonitorLink
        monitor = MonitorLink(config, "control", clock, session_id)
        closers.append(monitor)
    if log is None and log_dir is not None:
        from common.event_log import EventLog
        log = EventLog(Path(log_dir) / "control.jsonl", clock, max_mb=config.get("log_max_mb"))
        closers.append(log)

    cams = [camera_factory(scenario, cid, cam_link(), clock, setup.revision) for cid in cameras]
    galvo = GalvoNodeSim(config, galvo_link, clock, setup.revision)
    if real_monitor:                                                # the galvo stand-in gets its own link
        galvo.monitor = MonitorLink(config, "galvo", clock, galvo.session_id)
        closers.append(galvo.monitor)
    from common.galvo_model import GalvoModel
    from common.node_health import NodeHealth
    from sim.laser_rig import LaserRig
    size = config.get("cube_size_mm")
    truth = galvo_truth or GalvoModel.nominal(size, config.get("galvo_mirror_spacing_mm"))
    rig = LaserRig(galvo, scenario, size, config.get("ball_radius_mm"), truth=truth)
    for cam in cams:
        if hasattr(cam, "spot_source"):
            cam.spot_source = rig
    if galvo_model == "nominal":
        galvo_model = truth
    health = NodeHealth(clock, setup.revision) if monitor is not None else None
    control = ControlNode(config, setup, clock, links, log, monitor or NullMonitor(), session_id, health,
                          galvo_calibration_path=galvo_calibration_path, galvo_model=galvo_model,
                          recorder=recorder)
    driver = SlotDriver(control.step, clock, int(config.get("fusion_period_ms") * 1e6))
    return World(clock, cams, control, galvo, driver, scenario, closers, rig)
