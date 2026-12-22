"""Timed voltage-amplitude changes represented as additive waveform deltas."""

from dataclasses import dataclass
from collections.abc import Sequence

import numpy as np

from pqa.sources.disturbances.base import Disturbance

_CHANNELS = ("L1", "L2", "L3")


@dataclass(frozen=True, slots=True)
class TimedAmplitudeEvent:
    start_seconds: float
    duration_seconds: float
    rms_fraction: float
    affected_channels: tuple[str, ...] = _CHANNELS

    def __post_init__(self) -> None:
        start = float(self.start_seconds)
        duration = float(self.duration_seconds)
        fraction = float(self.rms_fraction)
        if not np.isfinite(start) or start < 0:
            raise ValueError("start_seconds must be finite and non-negative")
        if not np.isfinite(duration) or duration <= 0:
            raise ValueError("duration_seconds must be finite and positive")
        if not np.isfinite(fraction) or not 0 <= fraction <= 1.4:
            raise ValueError("rms_fraction must be finite and in [0, 1.4]")
        channels = tuple(str(channel).upper() for channel in self.affected_channels)
        if not channels or len(set(channels)) != len(channels):
            raise ValueError("affected_channels must be non-empty and unique")
        if any(channel not in _CHANNELS for channel in channels):
            raise ValueError("affected_channels must contain only L1, L2, and L3")
        object.__setattr__(self, "start_seconds", start)
        object.__setattr__(self, "duration_seconds", duration)
        object.__setattr__(self, "rms_fraction", fraction)
        object.__setattr__(self, "affected_channels", channels)


class AmplitudeDisturbance(Disturbance):
    """Apply non-overlapping amplitude events to the configured fundamental."""

    def __init__(self, events: Sequence[TimedAmplitudeEvent] = ()) -> None:
        self.events = tuple(events)
        if any(not isinstance(event, TimedAmplitudeEvent) for event in self.events):
            raise TypeError("events must contain TimedAmplitudeEvent instances")
        for index, event in enumerate(self.events):
            start = event.start_seconds
            end = start + event.duration_seconds
            for other in self.events[index + 1:]:
                overlaps = start < other.start_seconds + other.duration_seconds
                overlaps = overlaps and other.start_seconds < end
                shares_channel = bool(
                    set(event.affected_channels).intersection(other.affected_channels)
                )
                if overlaps and shares_channel:
                    raise ValueError("amplitude events may not overlap on an affected channel")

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
            raise ValueError("amplitude event durations must be at least one fundamental cycle")
        if not np.isfinite(fundamental_voltage_rms) or fundamental_voltage_rms <= 0:
            raise ValueError("fundamental_voltage_rms must be positive and finite")
        if len(fundamental_phase_offsets_deg) != 3:
            raise ValueError("fundamental_phase_offsets_deg must contain three offsets")

        t = indices / float(sample_rate)
        omega = 2.0 * np.pi * float(fundamental_frequency_hz)
        peak = float(fundamental_voltage_rms) * np.sqrt(2.0)
        output = [np.zeros(indices.shape, dtype=np.float64) for _ in _CHANNELS]
        for event in self.events:
            active = (t >= event.start_seconds) & (
                t < event.start_seconds + event.duration_seconds
            )
            scale_delta = event.rms_fraction - 1.0
            for phase_index, channel in enumerate(_CHANNELS):
                if channel not in event.affected_channels:
                    continue
                phase = np.deg2rad(fundamental_phase_offsets_deg[phase_index])
                fundamental = peak * np.sin(omega * t + phase)
                output[phase_index][active] += scale_delta * fundamental[active]
        return tuple(np.ascontiguousarray(channel, dtype=np.float64) for channel in output)


class VoltageDip(AmplitudeDisturbance):
    def __init__(
        self,
        start_seconds: float,
        duration_seconds: float,
        rms_fraction: float,
        affected_channels: Sequence[str] = _CHANNELS,
    ) -> None:
        if not 0.10 <= float(rms_fraction) < 0.90:
            raise ValueError("dip rms_fraction must be in [0.10, 0.90)")
        super().__init__((TimedAmplitudeEvent(
            start_seconds, duration_seconds, rms_fraction, tuple(affected_channels)
        ),))


class VoltageSwell(AmplitudeDisturbance):
    def __init__(
        self,
        start_seconds: float,
        duration_seconds: float,
        rms_fraction: float,
        affected_channels: Sequence[str] = _CHANNELS,
    ) -> None:
        if not 1.10 < float(rms_fraction) <= 1.40:
            raise ValueError("swell rms_fraction must be in (1.10, 1.40]")
        super().__init__((TimedAmplitudeEvent(
            start_seconds, duration_seconds, rms_fraction, tuple(affected_channels)
        ),))


class ThreePhaseInterruption(AmplitudeDisturbance):
    def __init__(self, start_seconds: float, duration_seconds: float, rms_fraction: float = 0.0) -> None:
        if not 0 <= float(rms_fraction) < 0.10:
            raise ValueError("interruption rms_fraction must be in [0, 0.10)")
        super().__init__((TimedAmplitudeEvent(
            start_seconds, duration_seconds, rms_fraction, _CHANNELS
        ),))