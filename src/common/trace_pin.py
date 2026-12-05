"""Logic-analyzer trace GPIO output with simulation spy support (TracePin)."""

from __future__ import annotations

import time

from common.clock_status import ClockStatus
from common.types import MonoNs


def _busy_wait_ns(duration_ns: int) -> None:
    target = time.monotonic_ns() + duration_ns
    while time.monotonic_ns() < target:
        pass


class TracePin:
    """Emit ~10 us stage-boundary and 1 ms full-second GPIO pulses (or record calls when pin is None)."""

    def __init__(self, pin: int | None, clock: ClockStatus | None = None) -> None:
        self.pin = pin
        self._clock = clock
        self.pulses: list[MonoNs] = []
        self.second_marks: list[MonoNs] = []
        self._gpio = None
        if pin is not None:
            try:
                from gpiozero import DigitalOutputDevice  # type: ignore[import-not-found]
                self._gpio = DigitalOutputDevice(int(pin), initial_value=False)
            except Exception:
                self._gpio = None

    def pulse(self) -> None:
        ts = self._clock.mono() if self._clock is not None else 0
        if self._gpio is not None:
            self._gpio.on()
            _busy_wait_ns(10_000)
            self._gpio.off()
        else:
            self.pulses.append(ts)

    def second_mark(self) -> None:
        ts = self._clock.mono() if self._clock is not None else 0
        if self._gpio is not None:
            self._gpio.on()
            _busy_wait_ns(1_000_000)
            self._gpio.off()
        else:
            self.second_marks.append(ts)

    def close(self) -> None:
        if self._gpio is not None:
            try:
                self._gpio.off()
                self._gpio.close()
            finally:
                self._gpio = None
