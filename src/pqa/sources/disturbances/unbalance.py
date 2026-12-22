"""Timed magnitude and phase unbalance as additive voltage deltas."""

from dataclasses import dataclass
from collections.abc import Sequence

import numpy as np

from pqa.sources.disturbances.base import Disturbance


@dataclass(frozen=True, slots=True)
class TimedUnbalanceEvent:
    start_seconds: float
    duration_seconds: float
    magnitude_factors: tuple[float, float, float] = (1.0, 1.0, 1.0)
    phase_delta_deg: tuple[float, float, float] = (0.0, 0.0, 0.0)

    def __post_init__(self) -> None:
        start = float(self.start_seconds)
        duration = float(self.duration_seconds)
        if not np.isfinite(start) or start < 0:
            raise ValueError("start_seconds must be finite and non-negative")
        if not np.isfinite(duration) or duration <= 0:
            raise ValueError("duration_seconds must be finite and positive")
        factors = tuple(float(value) for value in self.magnitude_factors)
        phases = tuple(float(value) for value in self.phase_delta_deg)
        if len(factors) != 3 or not all(np.isfinite(factors)):
            raise ValueError("magnitude_factors must contain three finite values")
        if any(value <= 0 or value > 1.5 for value in factors):
            raise ValueError("magnitude_factors must be in (0, 1.5]")
        if len(phases) != 3 or not all(np.isfinite(phases)):
            raise ValueError("phase_delta_deg must contain three finite values")
        object.__setattr__(self, "start_seconds", start)
        object.__setattr__(self, "duration_seconds", duration)
        object.__setattr__(self, "magnitude_factors", factors)
        object.__setattr__(self, "phase_delta_deg", phases)


class UnbalanceDisturbance(Disturbance):
    """Inject timed phase magnitude and/or phase-angle deviations."""

    def __init__(self, events: Sequence[TimedUnbalanceEvent] = ()) -> None:
        self.events = tuple(events)
        if any(not isinstance(event, TimedUnbalanceEvent) for event in self.events):
            raise TypeError("events must contain TimedUnbalanceEvent instances")
        ordered = sorted(self.events, key=lambda event: event.start_seconds)
        for previous, current in zip(ordered, ordered[1:]):
            if previous.start_seconds + previous.duration_seconds > current.start_seconds:
                raise ValueError("unbalance events may not overlap")

    def apply(
        self,
        n: np.ndarray,
        sample_rate: float,
        fundamental_frequency_hz: float,
        fundamental_voltage_rms: float,
        fundamental_phase_offsets_deg: Sequence[float],
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        indices = np.asarray(n, dtype=np.float64)
        if indices.ndim != 1 or not np.all(np.isfinite(indices)):
            raise ValueError("n must be a finite one-dimensional array")
        if not np.isfinite(sample_rate) or sample_rate <= 0:
            raise ValueError("sample_rate must be positive and finite")
        if not np.isfinite(fundamental_frequency_hz) or fundamental_frequency_hz <= 0:
            raise ValueError("fundamental_frequency_hz must be positive and finite")
        if any(
            event.duration_seconds + 1e-12 < 1.0 / fundamental_frequency_hz
            for event in self.events
        ):
            raise ValueError("unbalance event durations must be at least one fundamental cycle")
        if not np.isfinite(fundamental_voltage_rms) or fundamental_voltage_rms <= 0:
            raise ValueError("fundamental_voltage_rms must be positive and finite")
        if len(fundamental_phase_offsets_deg) != 3:
            raise ValueError("fundamental_phase_offsets_deg must contain three offsets")

        t = indices / float(sample_rate)
        omega = 2.0 * np.pi * float(fundamental_frequency_hz)
        peak = float(fundamental_voltage_rms) * np.sqrt(2.0)
        output = [np.zeros(indices.shape, dtype=np.float64) for _ in range(3)]
        for event in self.events:
            active = (t >= event.start_seconds) & (
                t < event.start_seconds + event.duration_seconds
            )
            for phase_index in range(3):
                baseline_phase = np.deg2rad(fundamental_phase_offsets_deg[phase_index])
                shifted_phase = baseline_phase + np.deg2rad(event.phase_delta_deg[phase_index])
                baseline = peak * np.sin(omega * t + baseline_phase)
                changed = (
                    peak
                    * event.magnitude_factors[phase_index]
                    * np.sin(omega * t + shifted_phase)
                )
                output[phase_index][active] += changed[active] - baseline[active]
        return tuple(np.ascontiguousarray(channel, dtype=np.float64) for channel in output)