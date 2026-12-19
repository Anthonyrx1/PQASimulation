from collections.abc import Sequence

import numpy as np

from pqa.sources.disturbances.base import Disturbance


class HarmonicDisturbance(Disturbance):
    """Superpose one configurable integer harmonic on selected channels."""

    def __init__(
        self,
        order: int = 5,
        amplitude_ratio: float = 0.0,
        phase_deg: float = 0.0,
        affected_channels: Sequence[str] = ("L1", "L2", "L3"),
    ) -> None:
        if isinstance(order, bool) or not isinstance(order, int) or order < 2:
            raise ValueError("harmonic order must be an integer of at least 2")
        ratio = float(amplitude_ratio)
        if not np.isfinite(ratio) or ratio < 0:
            raise ValueError("amplitude_ratio must be finite and non-negative")
        phase = float(phase_deg)
        if not np.isfinite(phase):
            raise ValueError("phase_deg must be finite")
        channels = tuple(str(channel).upper() for channel in affected_channels)
        if not channels or len(set(channels)) != len(channels):
            raise ValueError("affected_channels must be a non-empty set of unique channels")
        if any(channel not in ("L1", "L2", "L3") for channel in channels):
            raise ValueError("affected_channels must contain only L1, L2, and L3")
        self.order = order
        self.amplitude_ratio = ratio
        self.phase_deg = phase
        self.affected_channels = channels

    def apply(
        self,
        n: np.ndarray,
        sample_rate: float,
        fundamental_frequency_hz: float,
        fundamental_voltage_rms: float,
        fundamental_phase_offsets_deg: Sequence[float] = (0.0, -120.0, 120.0),
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        indices = np.asarray(n, dtype=np.float64)
        if indices.ndim != 1:
            raise ValueError("n must be a one-dimensional array")
        if not np.isfinite(sample_rate) or sample_rate <= 0:
            raise ValueError("sample_rate must be positive")
        if not np.isfinite(fundamental_frequency_hz) or fundamental_frequency_hz <= 0:
            raise ValueError("fundamental_frequency_hz must be positive")
        if not np.isfinite(fundamental_voltage_rms) or fundamental_voltage_rms <= 0:
            raise ValueError("fundamental_voltage_rms must be positive")
        if len(fundamental_phase_offsets_deg) != 3:
            raise ValueError("fundamental_phase_offsets_deg must contain three offsets")

        t = indices / float(sample_rate)
        harmonic_peak = (
            float(fundamental_voltage_rms)
            * float(self.amplitude_ratio)
            * np.sqrt(2.0)
        )
        omega = 2.0 * np.pi * float(fundamental_frequency_hz) * float(self.order)
        configured_phase = np.deg2rad(self.phase_deg)
        channels = {
            "L1": np.zeros(indices.shape, dtype=np.float64),
            "L2": np.zeros(indices.shape, dtype=np.float64),
            "L3": np.zeros(indices.shape, dtype=np.float64),
        }

        for channel_index, channel_name in enumerate(("L1", "L2", "L3")):
            if channel_name not in self.affected_channels:
                continue
            fundamental_offset = np.deg2rad(fundamental_phase_offsets_deg[channel_index])
            harmonic_phase = (
                float(self.order) * fundamental_offset
                + configured_phase
            )
            channels[channel_name] = harmonic_peak * np.sin(
                omega * t + harmonic_phase
            )

        return (
            np.array(channels["L1"], dtype=np.float64, copy=True, order="C"),
            np.array(channels["L2"], dtype=np.float64, copy=True, order="C"),
            np.array(channels["L3"], dtype=np.float64, copy=True, order="C"),
        )

    @property
    def H5_ratio(self) -> float:
        return self.amplitude_ratio

    apply_voltage = apply


FifthHarmonicDisturbance = HarmonicDisturbance