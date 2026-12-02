# ADR-VLT-016 - Compact reference installation and ordinary room lighting

- **Status:** amended 2026-12-02 at the user's request for a submission-ready compact design. The original 2026-11-19 Gate 2 decision remains historical; physical installation and qualification are pending.
- **Revision:** 2
- **Feature:** VLT
- **Amendment:** ADR-VLT-025; concept version 0.2; profile VLT-CAM-2.

## Context

The requested maximum camera distance is 750 mm from each lens optical centre to the centre of the resting ball. It is not a cube-edge distance. A 750 mm cube is retained as the selected enclosure geometry. Three cameras and Raspberry Pi 3 Model B+ nodes remain. No construction or measured optical/timing pass is claimed.

## Decision

### Volume, frame and motion

| Item | Selected reference value |
| --- | --- |
| Cube | 750 x 750 x 750 mm; origin at a floor corner; x/y along the floor; z up |
| Rest centre | (375, 375, 300) mm; measure actual position independently |
| Suspension | Pivot (375, 375, 1300) mm; pivot-to-ball-centre length 1000 mm |
| Ball and movement | Matte white 50 mm sphere; 100-300 mm horizontal release, any azimuth; speed <=1000 mm/s, acceleration <=4000 mm/s^2 |
| Centre envelope | x/y 75-675 mm; z 300-346.1 mm; include the 25 mm ball radius in view/clearance checks |
| Structure | Grey base and far walls x=750 and y=750. Front faces, front corner and camera sight bundles remain open; no front-corner post in Camera2's diagonal view. Rigid suspension bridge at z=1300 is above all camera-to-ball rays |
| Space | Camera/cube footprint about 1.06 x 1.06 m excluding stand feet; reserve about 2.5 x 2.5 m and 2.2 m clear room height for the complete galvo installation; base <=100 mm above floor |

### Camera mounting

All cameras aim at (375, 375, 323) mm. All image-up reference vectors are world +z, projected perpendicular to the optical axis.

| Camera | Optical centre, mm | Distance to resting centre, mm | View |
| --- | --- | --- | --- |
| 0 | (-305, 375, 590) | 739.26 | Elevated open-side view |
| 1 | (375, -305, 590) | 739.26 | Elevated open-side view |
| 2 | (-53, -53, 724) | 739.02 | Diagonal front view from above |

Nominal distances are about 740 mm, leaving installation tolerance below the 750 mm maximum. Acceptance measures each distance plus its uncertainty <=750 mm. Cameras cover the complete ball envelope, not every cube corner. Marker visibility and every scan/check/reference point are separate obligations.

The selected Camera Module 3 Wide / IMX708 uses rolling shutter. Sensor mode 1536x864, 10 bit, native crop (768,432)/3072x1728, 2x2 binning; output 640x360. Nominal 2.75 mm optics and 1.4 um sensor pitch give a pinhole audit FOV about 76.05 x 47.49 degrees. The often quoted 79 x 48 degrees is only an approximate crop-derived optical estimate, never a measured mode guarantee. Lens distortion, focus, delivered mode and actual FOV require qualification.

The nominal audit needs about 52.79 x 28.87 degrees for Cameras0/1 and 52.57 x 40.99 degrees for Camera2. It includes the whole sphere and leaves 10% of image width/height unused. Minimum nominal ball diameter is 20.4 px, above the 14 px target. These are geometric calculations only. Actual support occlusions, contrast, calibration and per-pair 3D error remain bench tests.

### Background and lighting

Use matte medium-grey floor and far walls, approximately RAL 7037, with the room's ordinary ceiling lighting. No extra lamps, deliberate dimming, over-lighting or direct sun patch. White ball and red spot must meet detection/calibration acceptance with frozen settings. Grey panels are not a certified laser enclosure.

### Calibration markers

Use 18 DICT_4X4_50 markers, IDs 0-17. Coded square 140 mm, white margin 20 mm, total pad 180 mm. Every pad lies inside its 750 mm panel. Measure actual corners; nominal design geometry is not calibration.

| Plane | ID and centre in cube mm |
| --- | --- |
| floor | 0: (290, 400, 0); 1: (470, 400, 0); 2: (650, 400, 0); 3: (290, 650, 0); 4: (470, 650, 0); 5: (650, 650, 0) |
| xwall | 6: (750, 290, 120); 7: (750, 470, 120); 8: (750, 650, 120); 9: (750, 290, 330); 10: (750, 470, 330); 11: (750, 650, 330) |
| ywall | 12: (290, 750, 120); 13: (470, 750, 120); 14: (650, 750, 120); 15: (290, 750, 330); 16: (470, 750, 330); 17: (650, 750, 330) |

Floor U=(1,0,0), V=(0,-1,0); x wall U=(0,-1,0), V=(0,0,-1); y wall U=(1,0,0), V=(0,0,-1). Printed TL/TR/BR/BL coded corners are P-70U-70V, P+70U-70V, P+70U+70V, P-70U+70V.

Nominal complete/readable marker counts (floor/x wall/y wall) are 4/6/5, 6/5/6 and 5/6/6 for Cameras0/1/2. Require at least four complete readable markers on each of at least two planes. These counts do not prove readability under occlusion or a well-conditioned intrinsic fit. The physical tests retain <=0.5 px residual, startup calibration <=10 s, pose-check timing and full 3D accuracy requirements.

### Galvo geometry and calibration points

Galvo optical centre (-1250, -1250, 2050) mm, neutral aim (375, 375, 375) mm. Moving it sufficiently back preserves the complete-cube angle requirement. The largest ideal corner angle is 13.141 degrees; reserving 10% of usable half-angle requires 14.602 degrees. Select >=15 degrees usable optical half-angle, verified with the actual DAC/driver levels. The unamplified nominal +/-8.9 degrees remains insufficient; preserve the verified level-matching/driver qualification of ADR-VLT-015. No physical angle or settling pass is claimed.

Use the following 25 local points per panel, 75 total. Floor maps (u,v)->(u,v,0); x wall maps (u,v)->(750,u,v); y wall maps (u,v)->(u,750,v). Each point is nominally seen by at least two cameras, outside every marker pad with >=10 mm clearance and within the cube. Replace a physically occluded point with a reviewed visible grey point and version the map.

| Panel | Local (u,v) points, mm |
| --- | --- |
| floor | (380, 300); (20, 730); (730, 20); (730, 550); (130, 460); (650, 280); (460, 550); (500, 90); (190, 640); (300, 500); (20, 570); (510, 240); (640, 130); (590, 500); (600, 20); (410, 180); (730, 200); (130, 730); (120, 560); (210, 530); (70, 650); (730, 110); (370, 550); (550, 160); (190, 400) |
| xwall | (380, 430); (20, 20); (730, 20); (730, 600); (20, 390); (370, 20); (550, 220); (220, 230); (180, 580); (510, 600); (620, 430); (40, 200); (730, 230); (550, 20); (190, 50); (190, 400); (340, 600); (380, 220); (60, 520); (500, 470); (110, 300); (270, 490); (620, 550); (730, 480); (140, 150) |
| ywall | (380, 430); (20, 20); (730, 20); (730, 600); (20, 390); (370, 20); (550, 220); (220, 230); (180, 580); (510, 600); (620, 430); (40, 200); (730, 230); (550, 20); (190, 50); (190, 400); (340, 600); (380, 220); (60, 520); (500, 470); (110, 300); (270, 490); (620, 550); (730, 480); (140, 150) |

Arming-check points: (380, 300, 0); (750, 225, 450); (225, 750, 450) mm. Each is nominally seen by all three cameras and is on grey surface. Scan dwell <=250 ms per point; arming-check dwell <=250 ms per point, complete arming check <=1 s.

### Completion checks

Measure cube/ball/rest position, marker corners, camera/galvo poses and locked lens position. Recheck the <=750 mm distance including measurement uncertainty, complete movement/marker/scan visibility, minimum pixel sizes, every camera pair, actual angle and timing. Then record the final reference set. NF-VLT-29 retains the electrical analyzer bench; no optical timing stimulus or photodiode is introduced.

## Consequences

Profile VLT-CAM-2 supersedes the IMX219/640x480 layout for this M4 amendment. Ordinary lighting, Pi 3, 80-120 observations/s, 45 ms T1 and the combined error budget remain binding. Hardware qualification is open, including autofocus lock, row timing, Python processing and actual FOV.

## Traces to

F-VLT-1/2/3/7/12/13/24/31/43/44, NF-VLT-1/17/18/21/32/35/36, ADR-VLT-015/020/022/025
