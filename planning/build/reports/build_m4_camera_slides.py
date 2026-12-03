#!/usr/bin/env python3
"""Short slide deck (16:9 PDF) for the class presentation of the M4 camera node report:

    output/pdf/Slides_M4_CameraNode_<team>.pdf

Same style as the M3 class slides (build_class_slides.py). Hand-picked summary of the
camera node report (build_m4_node_reports.py) for the compact setup ADR-VLT-026
(400 mm cube, 40 mm ball), accepted by the sponsor on 3 December 2026 (concept v2), plus
four slides on the camera team's test setup (test levels, bench, stubs, time measurement,
bench procedure). Owner by role only, no names.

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
DATE = "3 December 2026"
OUT_DIR = cs.OUT_DIR
STAMP = "1796256000"  # 3 Dec 2026, fixed so the PDF is reproducible
DECK = "M4 · camera node"
FONT = "Noto Sans, Segoe UI, sans-serif"


def title_slide() -> str:
    return f"""
#page(fill: navy, background: none, footer: none)[
  #set text(fill: white)
  #v(1fr)
  #text(11pt, weight: "bold", fill: laser, tracking: 0.1em)[DISTRIBUTED REAL-TIME SYSTEMS · WINTER TERM 2026]
  #v(0.2em)
  #text(34pt, weight: "bold")[{TEAM}]
  #v(-0.3em)
  #text(20pt)[Camera node — node design, test setup and node tests]
  #v(0.8em)
  #rect(width: 4cm, height: 3pt, fill: laser)
  #v(0.4em)
  #text(12pt, fill: rgb("#c9d6e3"))[Milestone M4 · owner: camera team · compact setup (ADR-VLT-026, accepted) \\ {DATE}]
  #v(1fr)
]
"""


def compact_svg() -> str:
    """Camera 0's 640 x 480 image of the 400 mm cube (ADR-VLT-026): panels, markers, ball swing."""
    import math
    F, S, R = 1357.0, 400.0, 20.0
    cam, aim = (-1440.0, 200.0, 810.0), (200.0, 200.0, 200.0)

    def sub(a, b): return tuple(x - y for x, y in zip(a, b))
    def dot(a, b): return sum(x * y for x, y in zip(a, b))
    def cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
    def unit(a):
        n = math.sqrt(dot(a, a))
        return tuple(x / n for x in a)
    f = unit(sub(aim, cam))
    r = unit(cross(f, (0.0, 0.0, 1.0)))
    d = cross(f, r)
    sc, ox, oy = 0.85, 20.0, 20.0             # 640 x 480 image -> 544 x 408 svg px

    def px(p):
        v = sub(p, cam)
        z = dot(v, f)
        return ox + sc * (F * dot(v, r) / z + 320), oy + sc * (F * dot(v, d) / z + 240)

    def poly(pts, fill, stroke="none", extra=""):
        q = " ".join(f"{x:.1f},{y:.1f}" for x, y in map(px, pts))
        return f'<polygon points="{q}" fill="{fill}" stroke="{stroke}"{extra}/>'

    W, H = 745, 470
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
         f'font-family="{FONT}" font-size="15">']
    s.append(f'<rect x="{ox}" y="{oy}" width="{640 * sc}" height="{480 * sc}" fill="white" stroke="#16324f" stroke-width="2.5"/>')
    panels = {
        "floor": [(0, 0, 0), (S, 0, 0), (S, S, 0), (0, S, 0)],
        "wall x": [(S, 0, 0), (S, S, 0), (S, S, S), (S, 0, S)],
        "wall y": [(0, S, 0), (S, S, 0), (S, S, S), (0, S, S)],
    }
    shade = {"floor": "#c9d1db", "wall x": "#dde3ea", "wall y": "#d3dae3"}
    for k, pts in panels.items():
        s.append(poly(pts, shade[k], "#5b6b7d", ' stroke-width="1.5"'))
    h = 45.0
    loc = [(100, 100), (300, 100), (100, 300), (300, 300)]
    maps = {"floor": lambda u, v: (u, v, 0.0), "wall x": lambda u, v: (S, u, v), "wall y": lambda u, v: (u, S, v)}
    for k, m in maps.items():
        for u, v in loc:
            s.append(poly([m(u - h, v - h), m(u + h, v - h), m(u + h, v + h), m(u - h, v + h)], "#1d2733"))
    # ball swing envelope at ball height and the ball at rest
    amp, L, piv = 155.0, 1000.0, 1150.0
    ring = [(200 + amp * math.cos(t), 200 + amp * math.sin(t), piv - math.sqrt(L * L - amp * amp))
            for t in [i * 2 * math.pi / 64 for i in range(64)]]
    q = " ".join(f"{x:.1f},{y:.1f}" for x, y in map(px, ring))
    s.append(f'<polygon points="{q}" fill="none" stroke="#2a9d8f" stroke-width="2.5" stroke-dasharray="6 4"/>')
    bx, by = px((200.0, 200.0, 150.0))
    rad = sc * F * R / dot(sub((200.0, 200.0, 150.0), cam), f)
    s.append(f'<line x1="{bx:.1f}" y1="{by:.1f}" x2="{px((200.0, 200.0, 600.0))[0]:.1f}" y2="{oy:.1f}" stroke="#5b6b7d" stroke-width="1"/>')
    s.append(f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="{rad:.1f}" fill="white" stroke="#5b6b7d" stroke-width="1.5"/>')
    tx = ox + 640 * sc + 14
    s.append(f'<text x="{ox + 320 * sc:.1f}" y="{oy + 480 * sc + 24:.1f}" text-anchor="middle" fill="#16324f" font-weight="bold">'
             'camera 0 · 640 × 480 · ≈ 103 fps — whole cube in view</text>')
    s.append(f'<text x="{tx:.1f}" y="70" fill="#16324f" font-weight="bold">400 mm cube</text>')
    s.append(f'<text x="{tx:.1f}" y="90" fill="#16324f">12 markers, 90 mm</text>')
    s.append(f'<text x="{tx:.1f}" y="230" fill="#2a9d8f" font-weight="bold">ball swing</text>')
    s.append(f'<text x="{tx:.1f}" y="250" fill="#2a9d8f">± 150 mm</text>')
    s.append(f'<text x="{tx:.1f}" y="330" fill="#5b6b7d" font-weight="bold">40 mm ball</text>')
    s.append(f'<text x="{tx:.1f}" y="350" fill="#5b6b7d">≈ 31 px</text>')
    s.append("</svg>")
    return "\n".join(s)


# --------------------------------------------------------------------------- test-setup drawings

NAVY, LASER, TEAL, AMBER, SOFT, GREY, INK = "#16324f", "#d1495b", "#2a9d8f", "#e9a23b", "#eef2f7", "#5b6b7d", "#1d2733"


def _box(x, y, w, h, title, lines, accent=NAVY, fill=SOFT, size=13):
    s = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="7" fill="{fill}" stroke="{accent}" stroke-width="2"/>',
         f'<rect x="{x}" y="{y}" width="6" height="{h}" rx="3" fill="{accent}"/>',
         f'<text x="{x + 16}" y="{y + 24}" font-weight="bold" fill="{NAVY}" font-size="{size + 2}">{title}</text>']
    for k, t in enumerate(lines):
        s.append(f'<text x="{x + 16}" y="{y + 46 + k * (size + 7)}" fill="{INK}" font-size="{size}">{t}</text>')
    return "\n".join(s)


def _line(x1, y1, x2, y2, color=GREY, width=2.5, dash="", arrow=True):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    m = f' marker-end="url(#a{color[1:]})"' if arrow else ""
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{width}"{d}{m}/>'


def _label(x, y, t, color=GREY, anchor="middle", size=12, bold=False):
    w = ' font-weight="bold"' if bold else ""
    return f'<text x="{x}" y="{y}" text-anchor="{anchor}" fill="{color}" font-size="{size}"{w}>{t}</text>'


def _svg(W, H, body):
    marks = "".join(
        f'<marker id="a{c[1:]}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
        f'<path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>' for c in (GREY, NAVY, LASER, TEAL, AMBER))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
            f'font-family="{FONT}" font-size="13"><defs>{marks}</defs>\n{body}\n</svg>')


def bench_svg() -> str:
    """The camera bench: one camera node in front of the 400 mm cube, PC as grandmaster and receiver,
    laptop with monitor and logic analyzer, all on the isolated switch."""
    b = []
    # scene: cube with markers and the ball
    b.append(f'<rect x="10" y="30" width="200" height="300" rx="7" fill="white" stroke="{GREY}" stroke-width="2" stroke-dasharray="6 4"/>')
    b.append(_label(110, 56, "Reference installation", NAVY, bold=True, size=15))
    cx, cy = 55, 160
    b.append(f'<polygon points="{cx},{cy + 100} {cx + 100},{cy + 100} {cx + 125},{cy + 65} {cx + 25},{cy + 65}" fill="#c9d1db" stroke="{GREY}"/>')
    b.append(f'<polygon points="{cx + 25},{cy + 65} {cx + 125},{cy + 65} {cx + 125},{cy - 35} {cx + 25},{cy - 35}" fill="#dde3ea" stroke="{GREY}"/>')
    for mx, my in ((cx + 40, cy - 22), (cx + 85, cy - 22), (cx + 40, cy + 22), (cx + 85, cy + 22)):
        b.append(f'<rect x="{mx}" y="{my}" width="20" height="20" fill="{INK}"/>')
    b.append(f'<line x1="{cx + 65}" y1="72" x2="{cx + 65}" y2="{cy + 56}" stroke="{GREY}"/>')
    b.append(f'<circle cx="{cx + 65}" cy="{cy + 65}" r="10" fill="white" stroke="{INK}" stroke-width="1.5"/>')
    b.append(_label(110, 298, "400 mm cube · 12 markers", INK, size=14))
    b.append(_label(110, 318, "40 mm ball · room light", INK, size=14))
    # camera node
    b.append(_box(255, 105, 245, 130, "Camera node (under test)",
                  ["Raspberry Pi 3 B+ + Camera v2.1", "test image, FaultInjector", "camera ID 0 / 1 / 2"], TEAL, size=15))
    b.append(_line(210, 170, 251, 170, TEAL))
    b.append(_label(231, 160, "CSI-2", TEAL, size=13, bold=True))
    # switch
    b.append(_box(560, 135, 155, 70, "Isolated switch", ["no uplink"], GREY, size=15))
    b.append(_line(500, 170, 556, 170, NAVY, arrow=False))
    b.append(_label(528, 160, "Ethernet", NAVY, size=13, bold=True))
    # PC
    b.append(_box(760, 10, 265, 130, "PC (as control node)",
                  ["ptp4l grandmaster", "S1 control node + checker", "stamps every arrival"], NAVY, size=15))
    b.append(_line(715, 150, 756, 100, NAVY, arrow=False))
    # laptop
    b.append(_box(760, 175, 265, 130, "Monitoring laptop",
                  ["MonitorServer + dashboard", "Logic 2: BenchCapture", "TraceMerge after the run"], AMBER, size=15))
    b.append(_line(715, 190, 756, 235, NAVY, arrow=False))
    # logic analyzer
    b.append(_box(430, 300, 285, 95, "Saleae Logic 8", ["≥ 10 MS/s, 3.3 V inputs", "own clock, independent"], LASER, size=15))
    b.append(_line(370, 235, 440, 296, LASER))
    b.append(_label(305, 275, "trace pin → ch 4 / 5 / 6", LASER, size=14, bold=True))
    b.append(_line(715, 350, 756, 300, LASER))
    b.append(_label(742, 360, "USB", LASER, size=13, bold=True, anchor="start"))
    return _svg(1035, 405, "\n".join(b))


def stubs_svg() -> str:
    """Logic-test harness on a PC: the node code in the middle, every neighbour replaced."""
    b = []
    b.append(f'<rect x="295" y="20" width="410" height="310" rx="9" fill="white" stroke="{TEAL}" stroke-width="3"/>')
    b.append(_label(500, 50, "Camera node code (unchanged)", TEAL, bold=True, size=18))
    mods = [("FrameSource interface", 68), ("Detector · rolling-shutter rectification", 118), ("Calibrator · PoseChecker", 168),
            ("CameraNode loop · messages out", 218), ("ClockStatus interface", 268)]
    for t, y in mods:
        b.append(f'<rect x="315" y="{y}" width="370" height="40" rx="5" fill="{SOFT}" stroke="{GREY}"/>')
        b.append(_label(500, y + 26, t, INK, size=16))
    b.append(_box(5, 20, 250, 95, "Scenario", ["ball, spot, markers,", "camera pose"], AMBER, size=15))
    b.append(_box(5, 135, 250, 95, "SimFrameSource", ["rendered / recorded", "frames + image faults"], AMBER, size=15))
    b.append(_box(5, 250, 250, 80, "SimClock", ["offset, sync loss, steps"], AMBER, size=15))
    b.append(_line(130, 115, 130, 131, AMBER))
    b.append(_line(255, 175, 311, 90, AMBER))
    b.append(_line(255, 290, 311, 288, AMBER))
    b.append(_box(745, 20, 265, 95, "StateLink fault wrapper", ["drop, delay, duplicate,", "reorder, corrupt"], NAVY, size=15))
    b.append(_box(745, 135, 265, 95, "Contract checker", ["decodes + sequence-checks", "like the control node"], NAVY, size=15))
    b.append(_box(745, 250, 265, 80, "MonitorLink queue", ["read by the test"], NAVY, size=15))
    b.append(_line(685, 235, 741, 70, NAVY))
    b.append(_line(877, 115, 877, 131, NAVY))
    b.append(_line(685, 245, 741, 290, NAVY))
    b.append(_label(507, 362, "pytest on any PC · no camera, no network, no other node · time = SimClock (exact) · TracePin(None)", GREY, size=16, bold=True))
    return _svg(1015, 372, "\n".join(b))


def deck() -> str:
    n_l = len(m4.LOGIC_TESTS)
    n_i = len(m4.IO_TESTS)
    n_t = len(m4.TIMING_TESTS)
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
      At start it *calibrates itself* from the 12 ArUco markers in ≤ 10 s; while running it checks every second that it has not moved.
      #v(0.5em)
      #let chip(t, c) = box(fill: c, radius: 4pt, inset: (x: 8pt, y: 5pt), text(12pt, fill: white, weight: "bold", t))
      #chip("T1 tracking", teal) #h(0.2em) #chip("T3 shutdown", laser) #h(0.2em) #chip("T6 supervision", amber) #h(0.2em) #chip("camera data loss", navy)
    ],
    [
      #set text(11pt)
      #table(columns: (auto, 1fr), stroke: none, inset: (x: 7pt, y: 6pt),
        fill: (_, y) => if y == 0 { navy } else if calc.odd(y) { soft } else { white },
        table.header(..([Instance], [Mounting (mm)]).map(x => text(fill: white, weight: "bold", x))),
        [*camera0*], [side view (−1440, 200, 810)],
        [*camera1*], [side view (200, −1440, 810)],
        [*camera2*], [high view (490, −240, 1760)],
      )
      #v(0.2em)
      #text(10.5pt, fill: grey)[All aim at (200, 200, 200) mm, the centre of the 400 mm cube · PTP slaves of the control node · owner: camera team]
    ])
  #v(0.5em)
  #rect(fill: soft, radius: 6pt, inset: 9pt, width: 100%)[#text(11.5pt)[*Own requirements:* F-VLT-1 ball · F-VLT-2 spot · F-VLT-12 calibration · F-VLT-17 rejoin · F-VLT-43 acquisition · F-VLT-44 calibration handoff · NF-VLT-17 · NF-VLT-21 reference data]]
]

#slide("Accepted change · ADR-VLT-026", "The compact setup")[
  #grid(columns: (1.45fr, 1fr), gutter: 0.5cm,
    align(center + horizon, image("m4_compact.svg", width: 100%)),
    [
      #set text(12pt)
      *Problem (R-1):* the 640 × 480 mode (≈ 103 fps) sees only ≈ 26.5° × 20°. The 800 mm cube would need the cameras ≈ 3.2 m away.
      #v(0.3em)
      *Decision:* shrink the setup, not the frame rate — a *400 mm cube* with a *40 mm table-tennis ball*. Every camera sees the whole cube from ≈ 1.6–1.75 m.
      #v(0.3em)
      #rect(fill: rgb("#e6f4f1"), radius: 6pt, inset: 8pt, width: 100%)[#text(11.5pt)[*Accepted* by the sponsor on 3 December 2026 (concept v2). One camera mode for calibration, galvo scan, arming check and tracking.]]
    ])
]

#slide("Accepted change · ADR-VLT-026", "What changed for the camera node")[
  #set text(11pt)
  #table(columns: (1.1fr, 1.3fr, 1.7fr), stroke: none, inset: (x: 8pt, y: 4.5pt),
    fill: (_, y) => if y == 0 { navy } else if calc.odd(y) { soft } else { white },
    table.header(..([Item], [Gate 2 (19 Nov)], [Now (concept v2)]).map(x => text(fill: white, weight: "bold", x))),
    [Cube / ball], [800 mm / 50 mm], [*400 mm / 40 mm* table-tennis ball],
    [Release (NF-VLT-1)], [100 … 300 mm, ≤ 1 m/s], [*100 … 150 mm*, ≤ 500 mm/s, ≤ 1500 mm/s²],
    [Cameras], [up to (700, 400, 2000) mm], [≤ 1.8 m high, all aim at (200, 200, 200); ball 28–34 px, ≈ 1.3 mm/px],
    [Markers / scan points], [18 × 140 mm / 75], [*12 × 90 mm* / 27, each seen by ≥ 2 cameras],
    [Galvo angle], [≈ 12.8° → needs an amplifier], [≈ 6.2° → within the DAC range (±8.9°)],
    [Error budget (NF-VLT-35)], [25 mm vs 25 mm radius], [6 + 4 + 5 + 2 = *17 mm* vs 20 mm radius; joint ≤ 18 mm p95],
  )
  #v(0.15em)
  #grid(columns: (1fr, 1fr), gutter: 0.45cm,
    rect(fill: soft, radius: 6pt, inset: 8pt, width: 100%)[#text(11.5pt)[*Unchanged:* camera mode 640 × 480, T1 budget 19 + 4 + 1 ms, all messages, node design and module tree.]],
    rect(fill: rgb("#e6f4f1"), radius: 6pt, inset: 8pt, width: 100%)[#text(11.5pt)[*Node report updated:* positions, 12 markers, CN-I1 checks the whole cube in view, new reference data set (NF-VLT-21).]],
  )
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
    card([Hardware], [• Raspberry Pi 3 B+, 4 × A53, 1 GB \ • Camera Module v2.1 on CSI-2 \ • Ethernet to the isolated switch, no Wi-Fi \ • 12 ArUco markers (90 mm) as passive reference]),
    card([Software], [• Raspberry Pi OS, minimal \ • Python 3 (ADR-VLT-023) \ • picamera2, NumPy, OpenCV + ArUco \ • linuxptp as clock slave \ • one systemd service, 5 processes], accent: navy),
    card([Toolchain and deploy], [• Git with review; pytest on any PC, the same tests on the target \ • no build step: one Python package \ • update over SSH (key only) to the reviewed commit \ • test image adds the FaultInjector], accent: laser),
  )
]

#slide("Test setup", "Three places, three kinds of test")[
  #grid(columns: (1fr, 1fr, 1fr), rows: (7.1cm,), gutter: 0.45cm,
    card([1 · PC, no hardware], [*__NL__ logic tests* CN-L1 … L__NL__ \ • node code against simulators \ • frames rendered or replayed from the reference data set \ • faults on demand: no ball, second blob, sync loss, late frames \ #text(10.5pt, fill: grey)[time: SimClock, exact · runs in every review]]),
    card([2 · Bench, one node], [*__NI__ I/O + __NT__ timing tests* \ • real Pi 3 + camera at the 400 mm cube \ • PC as PTP grandmaster and receiver \ • laptop: monitor + logic analyzer \ • 10-min loaded runs, FaultInjector \ #text(10.5pt, fill: grey)[repeated for camera 0, 1 and 2]], accent: navy),
    card([3 · With the other nodes], [*Final checks only* \ • CN-T4: transmission ≤ 1 ms against the real control node (S8) \ • CN-T7: exposure-time mapping from a recorded swing of all three cameras \ • CN-I9: restart while two other cameras track \ #text(10.5pt, fill: grey)[everything else passes before]], accent: laser),
  )
  #v(0.3em)
  #text(11.5pt)[*Rule:* a test that can run on the PC runs there; the bench only checks what needs the real camera, clock, network or CPU.]
]

#slide("Test setup", "The camera bench")[
  #align(center, image("m4_bench.svg", height: 7.3cm))
  #v(-0.3em)
  #text(11pt, fill: grey)[No optical stimulus (team decision): the analyzer sees the electrical part from the trace pulse on; exposure and readout come from the node timestamps (NF-VLT-29). The PC replaces the control node until it exists.]
]

#slide("Test setup", "Testing without the hardware and without the other nodes")[
  #v(0.2em)
  #align(center, image("m4_stubs.svg", width: 100%))
]

#slide("Test setup", "How the time is measured")[
  #set text(11pt)
  #table(columns: (1.25fr, 2.2fr, 1.4fr, 1.3fr), stroke: none, inset: (x: 8pt, y: 5.5pt),
    fill: (_, y) => if y == 0 { navy } else if calc.odd(y) { soft } else { white },
    table.header(..([Method], [What it measures], [Clock], [Used in]).map(x => text(fill: white, weight: "bold", x))),
    [*SimClock*], [simulated time in the logic tests: deadlines, sync flag, pose check], [simulated, exact], [CN-L4/5, L8 … L13],
    [*RtLoop*], [time around each loop callback; high-water mark and histogram of the 4 ms stage], [`CLOCK_MONOTONIC_RAW`], [CN-T1, T10, L14],
    [*Node timestamps*], [`t_exposure_ns`, `t_readout_ns`, `t_detected_ns`, `t_sent_ns` in every Observation], [shared PTP clock], [CN-T2, T3, T5],
    [*Receiver stamp*], [arrival at the PC / control node − `t_sent_ns`; uncertainty ≤ π = 1 ms stated], [shared PTP clock], [CN-T4, T5],
    [*Logic analyzer*], [trace pulses per Observation and per full second; π cross-check], [own crystal, ≥ 10 MS/s], [CN-I6, I7, T9],
    [*EventLog*], [start → exposure lock → first CameraCalibration; restarts], [local monotonic], [CN-I2, I4, I9, T8],
  )
  #v(0.2em)
  #text(11pt, fill: grey)[Self-reported times are checked against the analyzer: if they differ by more than π, clock and timestamp mapping are fixed first.]
]

#slide("Test setup", "Bench procedure per camera")[
  #set text(12pt)
  #let step(n, t, b, c) = rect(width: 100%, fill: soft, radius: 5pt, inset: (x: 10pt, y: 6pt), stroke: (left: 4pt + c))[
    #text(13pt, weight: "bold", fill: navy)[#n #h(0.3em) #t] #h(0.6em) #text(11.5pt, b)]
  #stack(spacing: 0.22cm,
    step("1", "Prepare", [test image on the card, camera ID set, node at its position aiming at (200, 200, 200)], grey),
    step("2", "Camera mode and view", [CN-I1: 640 × 480 at ≥ 80 fps, whole cube and all markers in view with ≥ 10 px margin], teal),
    step("3", "Clock", [PC as grandmaster: CN-I6 for 10 min, |offset| ≤ 0.5 ms; trace pins on the analyzer], navy),
    step("4", "Exposure and calibration", [CN-I2, CN-I4, CN-T8 (10 power-ups ≤ 10 s); CN-I5 turn the camera → `camera_moved` ≤ 1 s], teal),
    step("5", "One loaded 10-min run", [monitoring at maximum, pose check on: CN-T1 … T6 from the same run], laser),
    step("6", "Fault injection", [FaultInjector: CN-I8, CN-T9 (≤ 44 ms to `synced` false), CN-T10 (monitor stalled)], amber),
  )
  #v(0.1em)
  #text(11pt, fill: grey)[Every record keeps the camera instance, the software commit and the setup revision. No test is reported as passed yet.]
]

#slide("Node test specification", "Logic, I/O and timing tests")[
  #grid(columns: (1fr, 1fr, 1fr), rows: (2.6cm,), gutter: 0.45cm,
    stat("__NL__", "logic tests", "on any PC, no hardware", accent: teal),
    stat("__NI__", "I/O tests", "camera, clock, network on the target", accent: navy),
    stat("__NT__", "timing tests", "10-min loaded runs on the Pi 3", accent: laser),
  )
  #v(0.35em)
  #grid(columns: (1fr, 1fr, 1fr), rows: (3.2cm,), gutter: 0.45cm,
    card([CN-L1 ball detection], [Reference data of the 40 mm ball: within 3 px in ≥ 95 % of frames (F-VLT-1). Time: none, offline.]),
    card([CN-I1 camera mode], [640 × 480, ≥ 80 fps, whole 400 mm cube in view (F-VLT-43, R-1). Time: period of 10 000 sensor timestamps.], accent: navy),
    card([CN-T1 action stage], [WCET high-water mark ≤ 4 ms over 10 min (NF-VLT-18). Time: CLOCK_MONOTONIC_RAW.], accent: laser),
  )
  #v(0.3em)
  #text(11.5pt)[Every test names its requirement, the expected result and how the time is measured — the full list is in the node report.]
]

#slide("Open points and risks", "Each with an owner")[
  #set text(11pt)
  #table(columns: (0.95fr, 3fr, 1.7fr, 1fr), stroke: none, inset: (x: 8pt, y: 5pt),
    fill: (_, y) => if y == 0 { navy } else if calc.odd(y) { soft } else { white },
    table.header(..([ID], [Risk], [Check / lever], [Owner]).map(x => text(fill: white, weight: "bold", x))),
    [*R-1*], [Narrow 640 × 480 view: resolved by design (ADR-VLT-026), not yet measured], [CN-I1 on the bench in S2], [camera team],
    [*R-2*], [Python detection may exceed 4 ms per frame on the Pi 3], [CN-T1; region of interest], [camera team],
    [*Error budget*], [17 of 20 mm; prediction term ≈ 4.2 mm vs 4 mm share; light ball moved by drafts], [CN-L1; joint p95 in S8], [camera + control team],
    [*OQ-18*], [moved camera: no loop message tells the control node, 1 s exclusion not assured], [agree a mechanism before S2], [camera + control team],
    [*Calibration*], [focal length and distortion weakly determined in the 26.5° × 20° view], [CN-L9, CN-I4, CN-T8], [camera team],
    [*PTP*], [software timestamps on the Pi 3: ≤ 0.5 ms not yet measured], [CN-I6], [control + camera team],
  )
]
""".replace("__NL__", str(n_l)).replace("__NI__", str(n_i)).replace("__NT__", str(n_t)))
    return "".join(p)


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    svgs = {"m4_compact.svg": compact_svg(), "m4_bench.svg": bench_svg(), "m4_stubs.svg": stubs_svg()}
    for name, svg in svgs.items():
        (OUT_DIR / name).write_text(svg, encoding="utf-8")
    stem = f"Slides_M4_CameraNode_{TEAM.replace(' ', '_')}"
    typ, pdf = OUT_DIR / f"{stem}.typ", OUT_DIR / f"{stem}.pdf"
    typ.write_text(deck(), encoding="utf-8")
    res = subprocess.run([m4.typst_exe(), "compile", "--creation-timestamp", STAMP, str(typ), str(pdf)])
    if res.returncode == 0:
        typ.unlink()
        print(pdf)
    for name in svgs:
        (OUT_DIR / name).unlink()
    return res.returncode


if __name__ == "__main__":
    sys.exit(main())
