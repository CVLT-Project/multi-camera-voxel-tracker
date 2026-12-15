# ADR-VLT-029 — Test configuration *aiming measurement*

- **Status:** accepted · 2026-12-15 · sponsor (with concept v11)
- **Feature:** VLT
- **Traces to:** F-VLT-26, F-VLT-31, F-VLT-41, NF-VLT-2. Amends ADR-VLT-018 (effect monitoring) for this test configuration only; amends nothing else.

## Context

The team wants to measure on the real installation how far the laser spot lands from the ball, with the laser on. The first runs are expected to miss. Two rules would stop every such run before it yields data:

- **F-VLT-26, T6:** an aiming error above 50 mm for 500 ms raises an alarm. The laser goes off and the safe state latches, and only pressing and releasing the kill switch clears it.
- **F-VLT-31:** an arming check point more than 5 mm from its commanded position refuses arming and starts a galvo scan, so tracking never starts.

The dry run *laser disabled* (F-VLT-33) does not help, because no spot exists and nothing can be measured. The thresholds can't be raised far enough either: `aiming_error_max_mm` is a key, but the 5 mm check tolerance is fixed. Raising the limits would also hide the result that the measurement is meant to produce.

The laser is Class 2 (1 mW, ADR-VLT-015). The laser-safety procedure of NF-VLT-2 covers laser-on without an operator action.

## Decision

A fourth configuration, **aiming measurement** (key `aiming_measurement`, default false):

1. **Allowed** only with `profile = test` and `dry_run = none`; anything else is a configuration error at start. Like every configuration, it takes effect only at node start (F-VLT-41).
2. **T6 (F-VLT-26)** is logged as the diagnostic `aiming_error_exceeded` with the error and its duration. It is not an alarm: no laser-off, no safe state, no latch.
3. **Arming check (F-VLT-31):** an offset above 5 mm does not refuse arming. Every check point's offset is logged (`check_point_offset`). A point that can't be measured, the 250 ms per point, the 1 s total and F-VLT-42 still fail the check.
4. **Unchanged:**
   - T3 (spot more than 20 mm outside the cube): alarm and latch.
   - F-VLT-42 in every laser mode.
   - Ball loss (F-VLT-11), and every other safety fault and the latch (F-VLT-21).
   - The kill switch.
   - The galvo scan (F-VLT-13).
   - The galvo node and its rules (LaserPolicy, epoch blocking). Only the control node reads the key.
5. **Visible everywhere:** the control `status` reports `configuration = aiming_measurement`. The dashboard, the event log and the session recording therefore show it, and the PlausibilityChecker skips `missed_alarm` (T6).
6. **Laser safety:** the configuration is used only under the team's laser-safety procedure, with the responsible team role present (NF-VLT-2).

## Alternatives

- **Raise `aiming_error_max_mm` and add a key for the check tolerance:** keeps one configuration, but a demo installation could silently run with a loose tolerance. Not chosen.
- **Switches per check (`disable_t6`, `disable_arming_check`, …):** more freedom than the measurement needs, and every combination would have to be tested (F-VLT-41). Not chosen.
- **Measure offline only (galvo-scan residual, recorded check offsets):** measures the static aim, not the aim at the moving ball, which is what the team needs. Not chosen.

## Consequences

- With the laser on, a misaimed beam can stay on the setup for a whole run instead of 600 ms. T3 still turns the laser off when the spot leaves the cube. The kill switch and the laser-safety procedure carry the rest of the risk.
- A measurement run produces the aiming error of every update (control `status`, session recording) and each check point's offset.
- The demo profile can't use this configuration.
- Tests: F-VLT-26 and F-VLT-31 acceptance gain one case each in this configuration. F-VLT-41's mode test covers the new configuration.
- The code fix of the v8 keys in EffectSupervisor ships with the same change.
