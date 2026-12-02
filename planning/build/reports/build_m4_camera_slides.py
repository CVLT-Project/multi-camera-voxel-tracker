#!/usr/bin/env python3
"""Short slide deck (16:9 PDF) for the class presentation of the M4 camera node report:

    output/pdf/Slides_M4_CameraNode_<team>.pdf

Same style as the M3 class slides (build_class_slides.py). Hand-picked summary of the
camera node report (build_m4_node_reports.py) plus two slides on the proposed change
ADR-VLT-026 (two camera modes), which is not yet accepted. Owner by role only, no names.

Usage (from the repository root):
    python3 planning/build/reports/build_m4_camera_slides.py
"""

import pathlib
import subprocess
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import build_class_slides as cs  # noqa: E402  (STYLE and the deck helpers)
import build_m4_node_reports as m4  # noqa: E402  (typst_exe, test counts)

TEAM = cs.TEAM
DATE = "2 December 2026"
OUT_DIR = cs.OUT_DIR
STAMP = "1796169600"  # 2 Dec 2026, fixed so the PDF is reproducible
DECK = "M4 · camera node"


def title_slide() -> str:
    return f"""
#page(fill: navy, background: none, footer: none)[
  #set text(fill: white)
  #v(1fr)
  #text(11pt, weight: "bold", fill: laser, tracking: 0.1em)[DISTRIBUTED REAL-TIME SYSTEMS · WINTER TERM 2026]
  #v(0.2em)
  #text(34pt, weight: "bold")[{TEAM}]
  #v(-0.3em)
  #text(20pt)[Camera node — node design and node tests]
  #v(0.8em)
  #rect(width: 4cm, height: 3pt, fill: laser)
  #v(0.4em)
  #text(12pt, fill: rgb("#c9d6e3"))[Milestone M4 · owner: camera team \\ {DATE}]
  #v(1fr)
]
"""


def modes_svg() -> str:
    """One camera image: full-area calibration mode with the centred tracking crop inside."""
    W, H = 690, 430
    sx = 500 / 1640                       # scale binned 1640 px -> 500 svg px
    ox, oy = 20, 20
    fw, fh = 1640 * sx, 1232 * sx
    cx, cy, cw, ch = ox + 500 * sx, oy + 376 * sx, 640 * sx, 480 * sx
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
         'font-family="Noto Sans, sans-serif" font-size="15">']
    s.append(f'<rect x="{ox}" y="{oy}" width="{fw:.1f}" height="{fh:.1f}" rx="6" fill="#eef2f7" stroke="#16324f" stroke-width="2.5"/>')
    # markers on floor and walls, all inside the full frame
    for mx, my in [(60, 60), (230, 50), (410, 60), (40, 200), (450, 210), (60, 330), (230, 345), (420, 335), (150, 130), (330, 125)]:
        s.append(f'<rect x="{ox + mx}" y="{oy + my}" width="26" height="26" fill="#1d2733"/>'
                 f'<rect x="{ox + mx + 7}" y="{oy + my + 7}" width="12" height="12" fill="white"/>')
    # tracking crop
    s.append(f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{cw:.1f}" height="{ch:.1f}" fill="#d1495b" fill-opacity="0.12" '
             f'stroke="#d1495b" stroke-width="3"/>')
    # ball envelope inside the crop
    ex, ey = cx + cw / 2, cy + ch / 2
    s.append(f'<ellipse cx="{ex:.1f}" cy="{ey:.1f}" rx="{cw * 0.40:.1f}" ry="{ch * 0.30:.1f}" fill="none" stroke="#2a9d8f" '
             'stroke-width="2.5" stroke-dasharray="6 4"/>')
    s.append(f'<circle cx="{ex + 30:.1f}" cy="{ey + 4:.1f}" r="7" fill="white" stroke="#5b6b7d" stroke-width="1.5"/>')
    s.append(f'<text x="{ox + fw / 2:.1f}" y="{oy + fh + 26:.1f}" text-anchor="middle" fill="#16324f" font-weight="bold">'
             'calibration mode · 1640 × 1232 · 62.2° × 48.8° · ≈ 42 fps</text>')
    s.append(f'<text x="{cx + cw / 2:.1f}" y="{cy - 8:.1f}" text-anchor="middle" fill="#d1495b" font-weight="bold">'
             'tracking mode · 640 × 480</text>')
    s.append(f'<text x="{cx + cw / 2:.1f}" y="{cy + ch + 18:.1f}" text-anchor="middle" fill="#d1495b">26.5° × 20.1° · ≈ 103 fps</text>')
    s.append(f'<text x="{ox + fw + 12:.1f}" y="{ey - 6:.1f}" fill="#2a9d8f" font-weight="bold">ball swing</text>')
    s.append(f'<text x="{ox + fw + 12:.1f}" y="{ey + 13:.1f}" fill="#2a9d8f">± 300 mm</text>')
    s.append(f'<text x="{ox + fw + 12:.1f}" y="{oy + 60:.1f}" fill="#1d2733" font-weight="bold">18 markers</text>')
    s.append(f'<text x="{ox + fw + 12:.1f}" y="{oy + 79:.1f}" fill="#1d2733">75 scan points</text>')
    s.append("</svg>")
    return "\n".join(s)


def deck() -> str:
    n_l = sum(1 for t in m4.LOGIC_TESTS)
    n_i = sum(1 for t in m4.IO_TESTS)
    n_t = sum(1 for t in m4.TIMING_TESTS)
    style = cs.STYLE.replace('("Noto Sans", "Libertinus Serif")', '("Noto Sans", "Segoe UI", "Libertinus Serif")')
    p = [style.replace("__TITLE__", "M4 camera node").replace("__TEAM__", TEAM).replace("__DECK__", DECK)]
    p.append(title_slide())
    p.append(r"""
#slide("The node", "Three camera nodes, one job")[
  #grid(columns: (1.25fr, 1fr), gutter: 0.6cm,
    [
      #set text(13pt)
      Each camera node *captures ≥ 80 frames/s*, finds the *ball and the laser spot* in every frame, stamps the *exposure time* on the shared clock and sends *one Observation per frame* to the control node — also when nothing is seen.
      #v(0.35em)
      At start it *calibrates itself* from 18 ArUco markers in ≤ 10 s; while running it checks every second that it has not moved.
      #v(0.5em)
      #let chip(t, c) = box(fill: c, radius: 4pt, inset: (x: 8pt, y: 5pt), text(12pt, fill: white, weight: "bold", t))
      #chip("T1 tracking", teal) #h(0.2em) #chip("T3 shutdown", laser) #h(0.2em) #chip("T6 supervision", amber) #h(0.2em) #chip("camera data loss", navy)
    ],
    [
      #set text(11pt)
      #table(columns: (auto, 1fr), stroke: none, inset: (x: 7pt, y: 6pt),
        fill: (_, y) => if y == 0 { navy } else if calc.odd(y) { soft } else { white },
        table.header(..([Instance], [Mounting (mm)]).map(x => text(fill: white, weight: "bold", x))),
        [*camera0*], [side view (−1200, 400, 1000)],
        [*camera1*], [side view (400, −1200, 1000)],
        [*camera2*], [overhead (700, 400, 2000)],
      )
      #v(0.2em)
      #text(10.5pt, fill: grey)[All aim at (400, 400, 400) mm · PTP slaves of the control node · owner: camera team]
    ])
  #v(0.5em)
  #rect(fill: soft, radius: 6pt, inset: 9pt, width: 100%)[#text(11.5pt)[*Own requirements:* F-VLT-1 ball · F-VLT-2 spot · F-VLT-12 calibration · F-VLT-17 rejoin · F-VLT-43 acquisition · F-VLT-44 calibration handoff · NF-VLT-17 · NF-VLT-21 reference data]]
]

#slide("Timing budget", "24 of the 45 ms belong to the camera")[
  #let stage(w, c, top, bottom) = box(width: w * 1fr)[
    #rect(width: 100%, height: 1.4cm, fill: c, stroke: white + 1.5pt)[#align(center + horizon, text(15pt, fill: white, weight: "bold", top))]
    #align(center, text(10.5pt, fill: grey, bottom))]
  #grid(columns: (19fr, 4fr, 1.6fr, 20.4fr), gutter: 0pt,
    stage(1, teal, [19 ms], [1 input: next exposure + readout]),
    stage(1, teal, [4], [2 detect]),
    stage(1, grey, [1], []),
    stage(1, rgb("#c9d1db"), [21 ms], [control, galvo and slack]),
  )
  #v(0.1em)
  #align(center, text(11pt, fill: grey)[T1 tracking, firm, p99 ≤ 45 ms (NF-VLT-18) · T3 uses the same 19 + 4 + 1 ms of its 100 ms · T6: 13 ms of 600 ms])
  #v(0.4em)
  #grid(columns: (1fr, 1fr, 1fr), rows: (3.9cm,), gutter: 0.45cm,
    card([Input 19 ms], [Free-running capture ≥ 80 fps, *newest frame only*, exposure ≤ 2 ms; frame period ≤ 13 ms + readout ≤ 6 ms.]),
    card([Action 4 ms WCET], [Vectorised NumPy/OpenCV, loop *SCHED_FIFO on core 3*, GC off in the loop; overrun → late frame dropped and counted.], accent: laser),
    card([Transmission 1 ms], [Non-blocking UDP, JSON ≤ 1400 B, no retransmission. Every frame sent, so the camera is never aged out (25 ms).], accent: navy),
  )
]

#slide("Interfaces", "What goes in and out")[
  #set text(11.5pt)
  #table(columns: (1.15fr, 1.1fr, 2.4fr, 1fr), stroke: none, inset: (x: 8pt, y: 6pt),
    fill: (_, y) => if y == 0 { navy } else if calc.odd(y) { soft } else { white },
    table.header(..([Message / signal], [Direction], [Content], [Rate]).map(x => text(fill: white, weight: "bold", x))),
    [*Observation*], [out → control node], [ball and spot (or null), `t_exposure_ns`, sample times, exposure, gain, `synced`, stage times], [every frame, 80–120/s],
    [*CameraCalibration*], [out → control node], [K, distortion, rotation, translation, residual, markers, IDs], [every 500 ms],
    [*MonitorMessage*], [out → laptop], [status, health, events, images + mirror of every message], [best effort],
    [*PTP*], [↔ control node], [ptp4l software timestamps; sync state polled], [every 20 ms],
    [*Camera frames*], [in ← CSI-2], [640 × 480 stream, sensor timestamp, exposure, gain], [80–120 fps],
    [*Trace pin*], [out → logic analyzer], [10 µs pulse per Observation, 1 ms pulse per second], [per frame + 1/s],
  )
  #v(0.2em)
  #text(11pt, fill: grey)[Sensor: Camera Module v2.1 (IMX219, rolling shutter). No actuators. UDP unicast, JSON, newest wins.]
]

#slide("Platform", "Hardware, software and how the code gets on")[
  #grid(columns: (1fr, 1fr, 1fr), rows: (6.3cm,), gutter: 0.45cm,
    card([Hardware], [• Raspberry Pi 3 B+, 4 × A53, 1 GB \ • Camera Module v2.1 on CSI-2 \ • Ethernet to the isolated switch, no Wi-Fi \ • 18 markers as passive reference]),
    card([Software], [• Raspberry Pi OS, minimal \ • Python 3 (ADR-VLT-023) \ • picamera2, NumPy, OpenCV + ArUco \ • linuxptp as clock slave \ • one systemd service, 5 processes], accent: navy),
    card([Toolchain and deploy], [• Git with review; pytest on any PC, the same tests on the target \ • no build step: one Python package \ • update over SSH (key only) to the reviewed commit \ • test image adds the FaultInjector], accent: laser),
  )
]

#slide("Node test specification", "Logic, I/O and timing tests")[
  #grid(columns: (1fr, 1fr, 1fr), rows: (2.6cm,), gutter: 0.45cm,
    stat("__NL__", "logic tests", "on any PC, no hardware", accent: teal),
    stat("__NI__", "I/O tests", "camera, clock, network on the target", accent: navy),
    stat("__NT__", "timing tests", "10-min loaded runs on the Pi 3", accent: laser),
  )
  #v(0.35em)
  #grid(columns: (1fr, 1fr, 1fr), rows: (2.9cm,), gutter: 0.45cm,
    card([CN-L1 ball detection], [Reference data: within 3 px in ≥ 95 % of frames (F-VLT-1). Time: none, offline.]),
    card([CN-I5 moved camera], [Turn by a few degrees: `camera_moved` in ≤ 1 s (F-VLT-12). Time: shared-clock stamps.], accent: navy),
    card([CN-T1 action stage], [WCET high-water mark ≤ 4 ms over 10 min (NF-VLT-18). Time: CLOCK_MONOTONIC_RAW.], accent: laser),
  )
  #v(0.3em)
  #text(11.5pt)[*Stubs:* SimFrameSource + Scenario (camera and world) · SimClock (PTP) · StateLink fault wrapper · contract checker as control node · PC as PTP master · FaultInjector]
]

#slide("Open points and risks", "Each with an owner")[
  #set text(11.5pt)
  #table(columns: (0.8fr, 3fr, 1.7fr, 1fr), stroke: none, inset: (x: 8pt, y: 6pt),
    fill: (_, y) => if y == 0 { navy } else if calc.odd(y) { soft } else { white },
    table.header(..([ID], [Risk], [Check / lever], [Owner]).map(x => text(fill: white, weight: "bold", x))),
    [*R-1*], [640 × 480 at ≈ 103 fps sees only ≈ 26.5° × 20°; the layout needs ≥ 45°], [CN-I1 → ADR-VLT-026], [camera team],
    [*R-2*], [Python detection may exceed 4 ms per frame on the Pi 3], [CN-T1; region of interest], [camera team],
    [*NF-VLT-19*], [CPU ≤ 75 %, RAM ≤ 50 % at full rate not yet shown], [CN-T6], [camera team],
    [*PTP*], [software timestamps on the Pi 3: ≤ 0.5 ms not yet measured], [CN-I6], [control + camera team],
    [*Marker map*], [hand-measured corners enter every calibration], [measure in S4, ≤ 2 mm], [camera team],
  )
]

#slide("Proposed change · ADR-VLT-026", "Calibrate wide, track narrow")[
  #grid(columns: (1.45fr, 1fr), gutter: 0.5cm,
    align(center + horizon, image("m4_modes.svg", width: 100%)),
    [
      #set text(12pt)
      *Problem (R-1):* the fast mode crops the sensor; markers and scan points no longer fit.
      #v(0.3em)
      *Idea:* same sensor, same 2 × 2 binning — the fast image is just the centre of the full one. Calibrate in the *full mode*, then shift the image centre by (−500, −376) px.
      #v(0.3em)
      #rect(fill: soft, radius: 6pt, inset: 8pt, width: 100%)[#text(11.5pt)[Start: calibrate → galvo scan → arming check (full mode) → *CameraMode* = tracking → switch, ≤ 0.5 px check → track]]
    ])
]

#slide("Proposed change · ADR-VLT-026", "What changes for the camera node")[
  #set text(11pt)
  #table(columns: (0.9fr, 1.4fr, 2fr), stroke: none, inset: (x: 8pt, y: 4.5pt),
    fill: (_, y) => if y == 0 { navy } else if calc.odd(y) { soft } else { white },
    table.header(..([Item], [Now], [Proposed]).map(x => text(fill: white, weight: "bold", x))),
    [Camera modes], [640 × 480 for everything], [full area for calibration, 640 × 480 for tracking],
    [camera2 / aim], [(700, 400, 2000) / (400, 400, 400)], [(850, 400, 2350) / (400, 400, 320) for all],
    [T1 input stage], [13 + 6 = 19 ms], [10 + 10 = 20 ms (rolling readout ≈ 9.1 ms); reserve 4 → 3 ms],
    [Interfaces], [—], [new *CameraMode* message, control → camera],
    [Moved camera], [check every 1 s, restart], [check every 500 ms, recalibrates itself and rejoins],
    [F-VLT-26 (T3)], [spot > 20 mm outside the cube], [also *spot lost*: 3 frames without spot while the ball is seen → laser off ≤ 100 ms],
  )
  #v(0.15em)
  #grid(columns: (1fr, 1fr), gutter: 0.45cm,
    rect(fill: soft, radius: 6pt, inset: 8pt, width: 100%)[#text(11.5pt)[*Unchanged:* 3 cameras, 800 mm cube, 18 markers, 75 scan points — no change for the laser team.]],
    rect(fill: rgb("#fbebeb"), radius: 6pt, inset: 8pt, width: 100%)[#text(11.5pt)[*Status: proposed.* Needs team review; F-VLT-26 needs the sponsor. Report keeps the approved design until then.]],
  )
]
""".replace("__NL__", str(n_l)).replace("__NI__", str(n_i)).replace("__NT__", str(n_t)))
    return "".join(p)


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    svg = OUT_DIR / "m4_modes.svg"
    svg.write_text(modes_svg(), encoding="utf-8")
    stem = f"Slides_M4_CameraNode_{TEAM.replace(' ', '_')}"
    typ, pdf = OUT_DIR / f"{stem}.typ", OUT_DIR / f"{stem}.pdf"
    typ.write_text(deck(), encoding="utf-8")
    res = subprocess.run([m4.typst_exe(), "compile", "--creation-timestamp", STAMP, str(typ), str(pdf)])
    if res.returncode == 0:
        typ.unlink()
        print(pdf)
    svg.unlink()
    return res.returncode


if __name__ == "__main__":
    sys.exit(main())
