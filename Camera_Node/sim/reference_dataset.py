"""Synthetic reference-dataset exporter and NF-VLT-21 validator."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import cv2

from camera.detector import Detector
from camera.sim_camera import ImageFaults, SimFrameSource
from common.setup_identity import MarkerMap
from common.sim_clock import SimClock
from sim.scenario import Scenario


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def export_synthetic_reference(
    out_dir: Path,
    scenario: Scenario,
    marker_map: MarkerMap,
    profile: dict[str, Any],
    num_frames_per_camera: int = 8,
    frame_rate_hz: float = 100.0,
) -> Path:
    """Export lossless PNG frames + JSONL annotations + manifest matching NF-VLT-21."""
    out_dir.mkdir(parents=True, exist_ok=True)
    frames_dir = out_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    ann_path = out_dir / "annotations.jsonl"
    manifest_path = out_dir / "manifest.json"
    file_hashes: dict[str, str] = {}

    with ann_path.open("w", encoding="utf-8") as ann_fh:
        for cam_id in sorted(scenario.calibrations):
            clock = SimClock(t0=scenario.t0_ns)
            sim = SimFrameSource(
                scenario=scenario,
                camera_id=cam_id,
                profile=profile,
                clock=clock,
                marker_map=marker_map,
                faults=ImageFaults(no_ball=False),
                frame_rate_hz=frame_rate_hz,
                render_markers=False,
                rolling_shutter=False,
            )
            sim.start()
            det = Detector(profile)
            for _ in range(num_frames_per_camera):
                fr = sim.next_frame()
                assert fr is not None
                res = det.detect(fr, sim.row_time_ns)
                rel_png = f"frames/cam{cam_id}_{fr.seq:06d}.png"
                png_path = out_dir / rel_png
                bgr = cv2.cvtColor(fr.image, cv2.COLOR_RGB2BGR)
                cv2.imwrite(str(png_path), bgr)
                file_hashes[rel_png] = _sha256_file(png_path)

                record = {
                    "camera_id": cam_id,
                    "frame_seq": fr.seq,
                    "t_exposure_ns": str(fr.t_exposure_ns),
                    "frame_path": rel_png,
                    "ball": None if res.ball is None else {
                        "u": round(float(res.ball[0]), 3),
                        "v": round(float(res.ball[1]), 3),
                        "radius_px": round(float(res.ball[2]), 3),
                    },
                    "spot": None if res.spot is None else {
                        "u": round(float(res.spot[0]), 3),
                        "v": round(float(res.spot[1]), 3),
                    },
                    "laser_on": bool(scenario.laser_on(fr.t_exposure_ns)),
                    "case": "swing",
                    "reviewed_by": "synthetic",
                }
                ann_fh.write(json.dumps(record, separators=(",", ":")) + "\n")

    calibrations_json = {
        str(cid): {
            "type": "CameraCalibration",
            "schema_version": cal.schema_version,
            "profile_id": cal.profile_id,
            "camera_id": cal.camera_id,
            "session_id": cal.session_id,
            "setup_revision": cal.setup_revision,
            "calibration_id": cal.calibration_id,
            "K": list(cal.K),
            "distortion": list(cal.distortion),
            "R": list(cal.R),
            "t_mm": list(cal.t_mm),
            "reprojection_error_px": cal.reprojection_error_px,
            "marker_count": cal.marker_count,
            "marker_ids": list(cal.marker_ids),
        }
        for cid, cal in scenario.calibrations.items()
    }
    manifest = {
        "schema_version": 1,
        "t0_ns": str(scenario.t0_ns),
        "duration_s": scenario.duration_ns / 1e9,
        "release_mm": scenario.release_mm,
        "ball_radius_mm": scenario.ball_radius_mm,
        "rest_position_mm": list(scenario.rest_mm),
        "calibrations": calibrations_json,
        "file_hashes": file_hashes,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return out_dir


def validate_reference_dataset(path: Path) -> dict[str, Any]:
    """Validate NF-VLT-21 reference dataset files, schemas, timestamps, and hashes."""
    manifest_path = path / "manifest.json"
    ann_path = path / "annotations.jsonl"
    if not manifest_path.exists() or not ann_path.exists():
        raise ValueError("Reference dataset requires manifest.json and annotations.jsonl")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    file_hashes = manifest.get("file_hashes", {})
    lines = [ln for ln in ann_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if not lines:
        raise ValueError("annotations.jsonl is empty")

    last_ts: dict[int, int] = {}
    counts: dict[int, int] = {}
    for idx, line in enumerate(lines):
        rec = json.loads(line)
        for req in ("camera_id", "frame_seq", "t_exposure_ns", "ball", "spot", "laser_on", "case"):
            if req not in rec:
                raise ValueError(f"Line {idx + 1} missing required field {req}")
        cid = int(rec["camera_id"])
        t_exp = int(rec["t_exposure_ns"])
        if cid in last_ts and t_exp <= last_ts[cid]:
            raise ValueError(f"Non-monotonic t_exposure_ns for camera {cid} at line {idx + 1}")
        last_ts[cid] = t_exp
        counts[cid] = counts.get(cid, 0) + 1

        rel = rec.get("frame_path")
        if rel:
            fp = path / rel
            if not fp.exists():
                raise ValueError(f"Missing frame file {rel}")
            if rel in file_hashes and _sha256_file(fp) != file_hashes[rel]:
                raise ValueError(f"SHA-256 mismatch for {rel}")

    return {"records": len(lines), "per_camera": counts}
