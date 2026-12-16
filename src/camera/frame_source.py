"""picamera2 / libcamera FrameSource wrapper for VLT-CAM-1 (FrameSource)."""

from __future__ import annotations

import time
from typing import Any, NamedTuple

import numpy as np

from common.clock_status import ClockStatus
from common.types import Ns, Px


class CameraError(Exception):
    """Raised when camera startup, mode configuration, or capture fails."""


class Frame(NamedTuple):
    seq: int
    image: np.ndarray
    t_exposure_ns: Ns
    t_readout_ns: Ns
    exposure_us: int
    analogue_gain: float


def lock_exposure_gain(
    ae_exposure_us: float,
    ae_gain: float,
    exposure_min_us: int,
    exposure_max_us: int,
    gain_min: float,
    gain_max: float,
) -> tuple[int, float]:
    """Exposure and gain to lock from the settled auto-exposure values, keeping its image brightness.

    Brightness follows exposure x gain. Clamping the exposure alone (to keep motion blur within the
    profile's limit) would darken the image by the clamped-away factor, so the gain takes it over,
    up to its own limits.
    """
    exp = int(max(exposure_min_us, min(exposure_max_us, ae_exposure_us)))
    gain = float(ae_exposure_us) * float(ae_gain) / exp
    return exp, max(gain_min, min(gain_max, gain))


def sensor_min_frame_us(capture_cfg: dict[str, Any]) -> int:
    """Shortest sensor frame period in us: capture.sensor_frame_rate_hz, default the profile's maximum rate.

    The node works on the newest frame only, so a loop pass longer than one sensor period skips a frame;
    a lower sensor rate inside the profile's 80-120 /s (ADR-VLT-020) gives each pass more time.
    """
    lo = float(capture_cfg.get("minimum_frame_rate_hz", 80))
    hi = float(capture_cfg.get("maximum_frame_rate_hz", 120))
    rate = float(capture_cfg.get("sensor_frame_rate_hz", hi))
    if not lo <= rate <= hi:
        raise CameraError(f"sensor_frame_rate_hz {rate} outside the profile's {lo:g}-{hi:g} /s")
    return int(1_000_000 / rate)


class FrameSource:
    """Capture newest complete 640x480 RGB8 frames with locked startup exposure and timestamp mapping."""

    def __init__(self, profile: dict[str, Any], clock: ClockStatus) -> None:
        self._profile = profile
        self._clock = clock
        self._img_cfg = profile.get("image", {})
        self._cap_cfg = profile.get("capture", {})
        self.width = int(self._img_cfg.get("width_px", 640))
        self.height = int(self._img_cfg.get("height_px", 480))
        self._row_time_ns = int(self._cap_cfg.get("row_time_ns", 18_904))
        self._picam2: Any = None
        self._seq: int = 0
        self._latest_image: np.ndarray | None = None
        self._locked_exposure_us: int = int(self._cap_cfg.get("exposure_default_us", 1000))
        self._locked_gain: float = 2.0
        self.sensor_crop: tuple[int, ...] | None = None
        self.camera_model_name: str = ""

    def start(self) -> None:
        """Open picamera2 in VLT-CAM-1 (640x480 >= 80 fps), settle <= 5 s, and lock controls."""
        try:
            from picamera2 import Picamera2  # type: ignore[import-not-found]
        except Exception as exc:
            raise CameraError(f"picamera2 unavailable on this host: {exc}") from exc

        try:
            picam2 = Picamera2()
            props = getattr(picam2, "camera_properties", {}) or {}
            self.camera_model_name = str(props.get("Model", "unknown"))

            fps = float(self._cap_cfg.get("minimum_frame_rate_hz", 80))
            max_frame_us = int(1_000_000 / max(fps, 80.0))
            min_frame_us = sensor_min_frame_us(self._cap_cfg)
            # Note: in picamera2/libcamera, format="BGR888" delivers RGB byte order [R, G, B] in NumPy.
            config = picam2.create_video_configuration(
                main={"size": (self.width, self.height), "format": "BGR888"},
                buffer_count=2,
                queue=False,
                controls={
                    "FrameDurationLimits": (min_frame_us, max_frame_us),
                    "AeEnable": True,
                    "AwbEnable": True,
                },
            )
            picam2.configure(config)
            picam2.start()

            warmup_s = float(self._cap_cfg.get("warmup_max_s", 5.0))
            deadline = self._clock.mono() + int(warmup_s * 1_000_000_000)
            exp_min = int(self._cap_cfg.get("exposure_min_us", 250))
            exp_max = int(self._cap_cfg.get("exposure_max_us", 2000))
            gain_min = float(self._cap_cfg.get("analogue_gain_min", 1.0))
            gain_max = float(self._cap_cfg.get("analogue_gain_max", 8.0))

            meta: dict[str, Any] = {}
            while self._clock.mono() < deadline:
                req = picam2.capture_request()
                try:
                    meta = req.get_metadata()
                    if meta.get("AeLocked", False):
                        break
                finally:
                    req.release()
                time.sleep(0.05)

            exp, gain = lock_exposure_gain(
                float(meta.get("ExposureTime", self._locked_exposure_us)),
                float(meta.get("AnalogueGain", self._locked_gain)),
                exp_min, exp_max, gain_min, gain_max,
            )
            colour_gains = meta.get("ColourGains", (1.5, 1.5))
            if "ScalerCrop" in meta:
                self.sensor_crop = tuple(int(v) for v in meta["ScalerCrop"])
            if "FrameDuration" in meta and int(meta["FrameDuration"]) > 0:
                # Update row time conservatively when driver reports actual readout/line timing
                line_ns = meta.get("LineDuration")
                if line_ns is not None and int(line_ns) > 0:
                    self._row_time_ns = int(line_ns)

            picam2.set_controls({
                "AeEnable": False,
                "AwbEnable": False,
                "ExposureTime": exp,
                "AnalogueGain": gain,
                "ColourGains": colour_gains,
            })
            self._locked_exposure_us = exp
            self._locked_gain = gain
            self._picam2 = picam2
        except Exception as exc:
            raise CameraError(f"failed to start IMX219 stream: {exc}") from exc

    def row_time_ns(self, v: Px) -> int:
        """Exposure-time offset in ns of image row v relative to frame mid-exposure."""
        mid_row = (self.height - 1) / 2.0
        return int(round((float(v) - mid_row) * self._row_time_ns))

    def next_frame(self, timeout_ms: int = 20) -> Frame | None:
        """Wait for the next frame; map CLOCK_BOOTTIME SensorTimestamp to shared clock."""
        if self._picam2 is None:
            raise CameraError("FrameSource not started")
        del timeout_ms
        req = self._picam2.capture_request()
        try:
            meta = req.get_metadata()
            sensor_ts = meta.get("SensorTimestamp")
            if sensor_ts is None:
                return None  # Never invent an exposure timestamp from arrival time
            img = req.make_array("main")
            boot_now = self._clock.boottime()  # SensorTimestamp is CLOCK_BOOTTIME (ClockStatus.boottime)
            shared_now = self._clock.now()
            offset_to_shared = shared_now - boot_now
            exp_us = int(meta.get("ExposureTime", self._locked_exposure_us))
            gain = float(meta.get("AnalogueGain", self._locked_gain))
            t_exp_ns = int(sensor_ts) + (exp_us * 1000) // 2 + (self._row_time_ns * self.height) // 2 + offset_to_shared
            t_ro_ns = int(sensor_ts) + exp_us * 1000 + self._row_time_ns * self.height + offset_to_shared
            seq = self._seq
            self._seq = (self._seq + 1) & 0xFFFFFFFF
            self._latest_image = img
            return Frame(
                seq=seq,
                image=img,
                t_exposure_ns=t_exp_ns,
                t_readout_ns=t_ro_ns,
                exposure_us=exp_us,
                analogue_gain=gain,
            )
        finally:
            req.release()

    def full_frame(self) -> np.ndarray:
        if self._latest_image is not None:
            return self._latest_image
        frame = self.next_frame()
        if frame is None:
            raise CameraError("no frame available for full_frame()")
        return frame.image

    def close(self) -> None:
        if self._picam2 is not None:
            try:
                self._picam2.stop()
            finally:
                self._picam2 = None
