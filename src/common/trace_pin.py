"""Logic-analyzer trace GPIO output with simulation spy support (TracePin)."""

from __future__ import annotations

from common.clock_status import ClockStatus
from common.types import MonoNs


class TracePin:
    """Emit stage-boundary and full-second GPIO pulses (or record calls when pin is None)."""

    def __init__(self, pin: int | None, clock: ClockStatus | None = None) -> None:
        self.pin = pin
        self._clock = clock
        self.pulses: list[MonoNs] = []
        self.second_marks: list[MonoNs] = []
        self._gpio = None
        if pin is not None:
            try:
                from gpiozero import DigitalOutputDevice  # type: ignore[import-not-found]
                self._gpio = DigitalOutputDevice(pin, initial_value=False)
            except Exception:
                self._gpio = None

    def pulse(self) -> None:
        ts = self._clock.mono() if self._clock is not None else 0
        if self._gpio is not None:
            self._gpio.on()
            self._gpio.off()
        else:
            self.pulses.append(ts)

    def second_mark(self) -> None:
        ts = self._clock.mono() if self._clock is not None else 0
        if self._gpio is not None:
            self._gpio.on()
            self._gpio.off()
        else:
            self.second_marks.append(ts)
