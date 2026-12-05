"""Offline CN-T7 exposure-time mapping offset estimator across 3 cameras.

Estimates each camera's residual timestamp offset (ms) by comparing its ball rays
against the 3D trajectory triangulated from the two reference cameras over a swing.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from common.camera_model import CameraModel
from common.messages import CameraCalibration, Observation


@dataclass(frozen=True)
class OffsetEstimate:
    camera_id: int
    offset_ms: float
    min_residual_mm: float
    passed: bool


def _triangulate_two_rays(o1: np.ndarray, d1: np.ndarray, o2: np.ndarray, d2: np.ndarray) -> np.ndarray:
    """Closest midpoint between two 3D rays."""
    w0 = o1 - o2
    a = float(np.dot(d1, d1))
    b = float(np.dot(d1, d2))
    c = float(np.dot(d2, d2))
    d = float(np.dot(d1, w0))
    e = float(np.dot(d2, w0))
    denom = a * c - b * b
    if abs(denom) < 1e-9:
        return 0.5 * (o1 + o2)
    sc = (b * e - c * d) / denom
    tc = (a * e - b * d) / denom
    p1 = o1 + sc * d1
    p2 = o2 + tc * d2
    return 0.5 * (p1 + p2)


def _ray_point_distance(origin: np.ndarray, direction: np.ndarray, pt: np.ndarray) -> float:
    v = pt - origin
    proj = float(np.dot(v, direction))
    closest = origin + proj * direction
    return float(np.linalg.norm(pt - closest))


def estimate_camera_time_offset(
    target_cam_id: int,
    observations_by_cam: dict[int, list[Observation]],
    calibrations: dict[int, CameraCalibration],
    search_range_ms: float = 5.0,
    step_ms: float = 0.05,
    max_allowed_ms: float = 0.5,
) -> OffsetEstimate:
    """Estimate target_cam_id's time offset relative to the peer camera pair."""
    peers = [cid for cid in sorted(calibrations) if cid != target_cam_id]
    if len(peers) < 2:
        raise ValueError("Need at least two peer cameras to triangulate reference 3D points")

    models = {cid: CameraModel(cal) for cid, cal in calibrations.items()}
    peer_a, peer_b = peers[0], peers[1]

    obs_a = [o for o in observations_by_cam.get(peer_a, []) if o.ball is not None]
    obs_b = [o for o in observations_by_cam.get(peer_b, []) if o.ball is not None]
    obs_t = [o for o in observations_by_cam.get(target_cam_id, []) if o.ball is not None]
    if len(obs_a) < 5 or len(obs_b) < 5 or len(obs_t) < 5:
        raise ValueError("Insufficient ball observations for CN-T7 offset fit")

    # Build peer 3D trajectory points by interpolating peer_b observation rays to peer_a sample time
    t_b = np.array([o.t_ball_sample_ns or o.t_exposure_ns for o in obs_b], dtype=np.float64)
    u_b = np.array([o.ball.u for o in obs_b if o.ball is not None], dtype=np.float64)
    v_b = np.array([o.ball.v for o in obs_b if o.ball is not None], dtype=np.float64)

    ref_t_ns: list[float] = []
    ref_pts: list[np.ndarray] = []
    for oa in obs_a:
        ta = float(oa.t_ball_sample_ns or oa.t_exposure_ns)
        if ta < t_b[0] or ta > t_b[-1]:
            continue
        assert oa.ball is not None
        ub = float(np.interp(ta, t_b, u_b))
        vb = float(np.interp(ta, t_b, v_b))
        ra = models[peer_a].ray(oa.ball.u, oa.ball.v)
        rb = models[peer_b].ray(ub, vb)
        p3d = _triangulate_two_rays(
            np.asarray(ra.origin), np.asarray(ra.direction),
            np.asarray(rb.origin), np.asarray(rb.direction),
        )
        ref_t_ns.append(ta)
        ref_pts.append(p3d)

    if len(ref_t_ns) < 5:
        raise ValueError("Overlapping peer window too short for CN-T7 offset fit")

    ref_t_arr = np.asarray(ref_t_ns, dtype=np.float64)
    ref_xyz = np.asarray(ref_pts, dtype=np.float64)

    t_rays = []
    t_times = []
    for ot in obs_t:
        tt = float(ot.t_ball_sample_ns or ot.t_exposure_ns)
        if tt < ref_t_arr[5] or tt > ref_t_arr[-6]:
            continue
        assert ot.ball is not None
        rt = models[target_cam_id].ray(ot.ball.u, ot.ball.v)
        t_times.append(tt)
        t_rays.append((np.asarray(rt.origin), np.asarray(rt.direction)))

    if not t_rays:
        raise ValueError("Target camera samples outside overlapping peer range")

    shifts = np.arange(-search_range_ms, search_range_ms + 0.5 * step_ms, step_ms)
    best_shift = 0.0
    best_res = float("inf")
    for s_ms in shifts:
        s_ns = float(s_ms) * 1e6
        dists: list[float] = []
        for tt, (org, dvec) in zip(t_times, t_rays):
            t_query = tt - s_ns
            px = float(np.interp(t_query, ref_t_arr, ref_xyz[:, 0]))
            py = float(np.interp(t_query, ref_t_arr, ref_xyz[:, 1]))
            pz = float(np.interp(t_query, ref_t_arr, ref_xyz[:, 2]))
            dists.append(_ray_point_distance(org, dvec, np.array([px, py, pz])))
        rms = float(np.sqrt(np.mean(np.square(dists))))
        if rms < best_res:
            best_res = rms
            best_shift = float(s_ms)

    return OffsetEstimate(
        camera_id=target_cam_id,
        offset_ms=round(best_shift, 3),
        min_residual_mm=round(best_res, 3),
        passed=abs(best_shift) <= max_allowed_ms,
    )
