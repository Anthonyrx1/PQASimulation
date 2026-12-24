"""Simulation-only timed transient and signaling disturbances."""

from dataclasses import dataclass
from collections.abc import Sequence

import numpy as np

from pqa.sources.disturbances.base import CurrentDisturbance, Disturbance


@dataclass(frozen=True, slots=True)
class TimedTransientEvent:
    start_seconds: float
    duration_seconds: float
    peak_fraction: float = 0.35
    affected_channels: tuple[str, ...] = ("L1", "L2", "L3")

    def __post_init__(self) -> None:
        if not np.isfinite(self.start_seconds) or self.start_seconds < 0:
            raise ValueError("start_seconds must be finite and non-negative")
        if not np.isfinite(self.duration_seconds) or self.duration_seconds <= 0:
            raise ValueError("duration_seconds must be finite and positive")
        if not np.isfinite(self.peak_fraction) or self.peak_fraction <= 0:
            raise ValueError("peak_fraction must be positive")


class TransientDisturbance(Disturbance):
    def __init__(self, events: Sequence[TimedTransientEvent]) -> None:
        self.events = tuple(events)

    def apply(
        self,
        n: np.ndarray,
        sample_rate: float,
        fundamental_frequency_hz: float,
        fundamental_voltage_rms: float,
        fundamental_phase_offsets_deg: Sequence[float],
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        output = [np.zeros(np.asarray(n).shape, dtype=np.float64) for _ in range(3)]
        t = np.asarray(n, dtype=np.float64) / sample_rate
        for event in self.events:
            active = (t >= event.start_seconds) & (
                t < event.start_seconds + event.duration_seconds
            )
            elapsed = t - event.start_seconds
            pulse = (
                event.peak_fraction
                * fundamental_voltage_rms
                * np.sqrt(2)
                * np.exp(-8.0 * elapsed)
                * np.sin(2 * np.pi * fundamental_frequency_hz * 8.0 * elapsed)
            )
            for phase, channel in enumerate(("L1", "L2", "L3")):
                if channel in event.affected_channels:
                    output[phase][active] += pulse[active]
        return tuple(np.ascontiguousarray(channel, dtype=np.float64) for channel in output)


class SignalingCarrierDisturbance(Disturbance):
    def __init__(self, frequencies_hz: Sequence[float], amplitude_fraction: float = 0.02) -> None:
        frequencies = tuple(float(value) for value in frequencies_hz)
        if any(not np.isfinite(value) or value <= 0 for value in frequencies):
            raise ValueError("signaling frequencies must be positive")
        if not np.isfinite(amplitude_fraction) or amplitude_fraction <= 0:
            raise ValueError("amplitude_fraction must be positive")
        self.frequencies_hz = frequencies
        self.amplitude_fraction = float(amplitude_fraction)

    def apply(
        self,
        n: np.ndarray,
        sample_rate: float,
        fundamental_frequency_hz: float,
        fundamental_voltage_rms: float,
        fundamental_phase_offsets_deg: Sequence[float],
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        t = np.asarray(n, dtype=np.float64) / sample_rate
        signal = np.zeros(t.shape, dtype=np.float64)
        for frequency in self.frequencies_hz:
            signal += (
                fundamental_voltage_rms
                * np.sqrt(2)
                * self.amplitude_fraction
                * np.sin(2 * np.pi * frequency * t)
            )
        return tuple(
            np.ascontiguousarray(signal, dtype=np.float64)
            for _ in range(3)
        )


@dataclass(frozen=True, slots=True)
class TimedInrushEvent:
    start_seconds: float
    duration_seconds: float
    surge_multiplier: float = 4.0


class CurrentInrushDisturbance(CurrentDisturbance):
    def __init__(self, events: Sequence[TimedInrushEvent]) -> None:
        self.events = tuple(events)

    def apply(
        self,
        n: np.ndarray,
        sample_rate: float,
        fundamental_frequency_hz: float,
        nominal_current_rms: float,
        fundamental_phase_offsets_deg: Sequence[float],
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        t = np.asarray(n, dtype=np.float64) / sample_rate
        output = [np.zeros(t.shape, dtype=np.float64) for _ in range(3)]
        for event in self.events:
            active = (t >= event.start_seconds) & (
                t < event.start_seconds + event.duration_seconds
            )
            elapsed = t - event.start_seconds
            surge = (
                nominal_current_rms
                * event.surge_multiplier
                * np.exp(-4.0 * elapsed)
            )
            for phase in range(3):
                output[phase][active] += surge[active]
        return tuple(np.ascontiguousarray(channel, dtype=np.float64) for channel in output)