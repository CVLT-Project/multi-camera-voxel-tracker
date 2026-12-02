# ADR-VLT-020 — Camera acquisition, exposure, calibration and data handoff

- **Status:** amended 2026-12-02; selected compact design per ADR-VLT-025. Original Gate 2 approval is historical. IMX708 rolling-shutter hardware, Pi 3 throughput, row timing and FOV remain physically unqualified.
- **Revision:** 2
- **Feature:** VLT
- **Would resolve (if accepted):** design choices in OQ-1/OQ-7/OQ-13, except camera model; amends ADR-VLT-001/012/016.
- **Machine-readable baseline:** ../VLT/camera-profile.json

## Decision

The fixed Observation plane is 640 x 360 px in profile VLT-CAM-2. Select the IMX708 1536x864 10-bit sensor mode with 2x2 binning and native crop (768,432)/3072x1728; downscale once without changing aspect ratio. Published maximum is 120 fps; 80-120 observations/s with <=13 ms frame wait remains a qualification target on each Pi 3, not a sensor-specification proof. Each frame produces one Observation including not-seen results; keep only the newest complete frame.

Use ordinary room lighting. Startup auto exposure/gain/white-balance has at most 5 s, within the existing 10 s camera-calibration budget. Initial exposure is 1000 us, allowed 250–2000 us; analogue gain 1–8, digital gain 1. Target white-ball luma 160–220 in 8-bit images. Freeze these settings until restart. Bounded startup autofocus may settle within the same 5 s; switch to manual AfMode and freeze/record lens position before calibration. A focus change invalidates the model. If contrast or timing cannot be achieved in normal room light within these bounds, qualification fails; do not silently add lamps or lengthen exposure.

Global shutter is acceptable. Rolling shutter is acceptable only with measured row-exposure timing and motion rectification into the common frame-mid-exposure image coordinates. Record raw ball/spot sample times separately; timestamp-mapping error must be ≤ 0.5 ms. An arrival/callback timestamp is not a substitute for exposure time. Camera driver/API binding is supplied with the selected camera and validated, not guessed here. For a resized detection row v, active binned sensor row=(v+0.5)*864/360-0.5. Use the validated first-active-row timestamp origin and real row time; 360 output rows are not 864 readout rows, and native crop offsets must not be added twice.

Require ball diameter >=14 px and coded marker short side >=12 px throughout the qualified movement/reference envelope. Camera origins are (-305, 375, 590), (375, -305, 590), (-53, -53, 724) mm, aimed at (375, 375, 323) mm. Every lens is nominally about 740 mm from the resting centre (375,375,300), and measured distance plus uncertainty must be <=750 mm. Nominal whole-ball coverage is checked with 10% image reserve; complete-cube camera coverage is not required. Use the full measured crop/resize/focus transform for K. Actual FOV and optical accuracy remain physical tests.

Use the 18 measured marker positions, 75 visible grey scan points and three arming-check points of ADR-VLT-016/profile VLT-CAM-2. Markers retain 140 mm coding and 20 mm white margin, with all pads inside the 750 mm panels. At least four complete readable markers on each of two planes are required. Scan and arming-point dwell <=250 ms; complete arming check <=1 s. Physical occlusion/readability and calibration conditioning remain qualification checks.

## Camera/control contract

Use UDP unicast, UTF-8 JSON, at most 1400 bytes per datagram. Schema version 1; finite numbers only; int64 clock values are signed decimal strings on wire, with int64 semantics internally. Observation data is never retransmitted or queued behind old frames. The observation schema is ../VLT/camera-observation.schema.json.

Each Observation binds camera ID (0/1/2), sender session, frame sequence, setup revision, image profile and calibration ID; includes common-frame t_exposure_ns, raw t_ball_sample_ns/t_spot_sample_ns (null for not-seen), exposure/gain, rectified ball centre/radius and spot or null, clock offset/sync state. Ball/spot positions refer to the same rectified image time, while source-age checks use the oldest actual feature sample contributing to the current position. Driver timing/rectification must pass the synthetic and recorded tests; no exposure timestamp is invented if metadata is missing.

A CameraCalibration state message repeats every 500 ms, including camera/session/profile/setup/calibration IDs, K (9 values), distortion (k1,k2,p1,p2,k3), rotation (9), translation in mm (3), measured fit residual and marker count. It uses the same byte cap and latest-state semantics. Control only uses frames after matching calibration is validated. Unknown-calibration frames are discarded, not held in a backlog.

setup_revision hashes the fixed installation/profile/marker-map manifest. Per-camera calibration results have separate calibration_id hashes, so an otherwise valid camera restart does not change every peer's setup identity. A newly validated session/calibration is adopted before using its observations; retired-session frames are rejected. This clarifies the earlier proposed global calibration-set identity. Two healthy cameras keep tracking while the third rejoins. CameraCalibration is state data, not an operator command. Generic transport implementations/modules remain in the later architecture.

## Acceptance and ownership

Sensor and actuator modules delivers the settings/driver binding, calibration, schema-valid observations and real Pi 3 qualification report. System design checks time/validity integration; Integration support supplies measured marker corners and repeatable replay. Test missing metadata, dropped frames, stale/duplicate data, unknown calibration, mismatched image mode/setup and camera restart. No hardware pass is claimed before measurement. The selected camera model is IMX708 Wide; delivered hardware, exact driver binding and every optical/timing result remain to be qualified.

## Traces to

F-VLT-1/2/3/7/12/17/22/23/24, NF-VLT-15/17/18/19/21/24/27/32/33, OQ-1/7/13, ADR-VLT-016/021/022
