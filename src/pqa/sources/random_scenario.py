"""Reproducible, finite random waveform scenarios (standards-informed only)."""

from __future__ import annotations

import math
import secrets
import time

import numpy as np

from pqa.domain.settings import HarmonicSettings, PQASettings
from pqa.domain.signal import SampleBlock
from pqa.sources.disturbances.amplitude import (
    AmplitudeDisturbance,
    TimedAmplitudeEvent,
)
from pqa.sources.disturbances.base import Disturbance
from pqa.sources.disturbances.base import CurrentDisturbance
from pqa.sources.disturbances.transient import (
    CurrentInrushDisturbance,
    SignalingCarrierDisturbance,
    TimedInrushEvent,
    TimedTransientEvent,
    TransientDisturbance,
)
from pqa.sources.disturbances.harmonics import HarmonicDisturbance
from pqa.sources.disturbances.unbalance import (
    TimedUnbalanceEvent,
    UnbalanceDisturbance,
)
from pqa.sources.generator import WaveformGenerator


class RandomScenarioSource:
    """Finite source composed from the existing deterministic generator."""

    def __init__(
        self,
        settings: PQASettings,
        duration_seconds: float,
        seed: int | None = None,
        event_count: int = 3,
        *,
        session_start_time: float | None = None,
    ) -> None:
        if not isinstance(settings, PQASettings):
            raise TypeError("settings must be PQASettings")
        duration = float(duration_seconds)
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError("duration_seconds must be positive and finite")
        if isinstance(event_count, bool) or not isinstance(event_count, int) or event_count < 0:
            raise ValueError("event_count must be a non-negative integer")
        if seed is not None and (
            isinstance(seed, bool) or not isinstance(seed, (int, np.integer)) or seed < 0
        ):
            raise ValueError("seed must be a non-negative integer or None")

        self.settings = settings
        self.seed = int(seed) if seed is not None else secrets.randbits(64)
        self._rng = np.random.Generator(np.random.PCG64(self.seed))
        self.duration_seconds = duration
        self._sample_count = int(round(duration * settings.sampling.sample_rate))
        self._session_start_time = (
            time.time() if session_start_time is None else float(session_start_time)
        )
        if not math.isfinite(self._session_start_time):
            raise ValueError("session_start_time must be finite")

        frequency = settings.scenario.fundamental_frequency_hz
        sample_rate = settings.sampling.sample_rate
        if sample_rate <= 2.0 * frequency:
            raise ValueError("sample rate must exceed twice the fundamental frequency")
        self._cycle_samples = int(math.ceil(sample_rate / frequency))
        if self._sample_count < self._cycle_samples:
            raise ValueError("duration_seconds must include at least one fundamental cycle")

        self.effective_harmonic_max = min(
            settings.features.h_max,
            math.floor(sample_rate / (2.0 * frequency)) - 1,
        )
        for configured in settings.disturbances:
            if not isinstance(configured, HarmonicSettings):
                raise TypeError("configured disturbances must be HarmonicSettings")
            if configured.order > self.effective_harmonic_max:
                raise ValueError(
                    f"configured harmonic order {configured.order} is not below Nyquist"
                )

        disturbances = self._create_disturbances(event_count)
        current_disturbances = self._create_current_disturbances()
        self._generator = WaveformGenerator(
            settings,
            disturbances=disturbances,
            session_start_time=self._session_start_time,
            current_disturbances=current_disturbances,
        )
        self._generated_samples = 0

    @property
    def session_metadata(self) -> dict[str, int | float | str]:
        return {
            "input_mode": "randomized_scenario",
            "random_seed": self.seed,
            "duration_seconds": self.duration_seconds,
            "effective_harmonic_max": self.effective_harmonic_max,
        }

    @property
    def sample_count(self) -> int:
        return self._sample_count

    def reset(self) -> None:
        self._generated_samples = 0
        self._generator.reset()

    def next_block(self) -> SampleBlock | None:
        if self._generated_samples >= self._sample_count:
            return None
        block = self._generator.next_block()
        if block is None:
            return None

        remaining = self._sample_count - self._generated_samples
        count = min(block.block_size, remaining)
        if count == block.block_size:
            output = block
        else:
            def trimmed(channel: np.ndarray) -> np.ndarray:
                return np.ascontiguousarray(channel[:count], dtype=np.float64)

            output = SampleBlock(
                voltage_l1=trimmed(block.voltage_l1),
                voltage_l2=trimmed(block.voltage_l2),
                voltage_l3=trimmed(block.voltage_l3),
                current_l1=trimmed(block.current_l1),
                current_l2=trimmed(block.current_l2),
                current_l3=trimmed(block.current_l3),
                neutral_current=(
                    trimmed(block.neutral_current)
                    if block.neutral_current is not None
                    else None
                ),
                sample_rate=block.sample_rate,
                first_sample_index=block.first_sample_index,
                session_start_time=block.session_start_time,
            )
        self._generated_samples += count
        return output

    def _create_disturbances(self, event_count: int) -> tuple[Disturbance, ...]:
        events: list[TimedAmplitudeEvent] = []
        unbalance_events: list[TimedUnbalanceEvent] = []
        total_cycles = self._sample_count // self._cycle_samples
        if event_count > total_cycles:
            raise ValueError("event_count exceeds the number of cycles in the scenario")

        thresholds = self.settings.thresholds
        maximum_start = total_cycles - (2 * event_count - 1) if event_count else total_cycles
        if maximum_start < 0:
            raise ValueError(
                "duration_seconds is too short for the requested events and recovery cycles"
            )
        cursor = int(self._rng.integers(0, min(3, maximum_start + 1)))
        for index in range(event_count):
            remaining_events = event_count - index - 1
            latest_end = total_cycles - remaining_events * 2
            maximum_duration = min(3, latest_end - cursor)
            if maximum_duration < 1:
                raise ValueError(
                    "duration_seconds is too short for the requested events and recovery cycles"
                )
            duration_cycles = int(self._rng.integers(1, maximum_duration + 1))
            kind = int(self._rng.integers(0, 5))
            start_sample = cursor * self._cycle_samples
            start_seconds = start_sample / self.settings.sampling.sample_rate
            duration_samples = duration_cycles * self._cycle_samples
            duration_seconds = duration_samples / self.settings.sampling.sample_rate

            if kind == 0 and thresholds.dip_fraction > 0.10:
                fraction = float(self._rng.uniform(0.10, thresholds.dip_fraction))
                events.append(TimedAmplitudeEvent(
                    start_seconds, duration_seconds, fraction
                ))
            elif kind == 1 and thresholds.swell_fraction < 1.40:
                fraction = float(self._rng.uniform(thresholds.swell_fraction, 1.40))
                if fraction <= thresholds.swell_fraction:
                    fraction = float(np.nextafter(thresholds.swell_fraction, 1.40))
                events.append(TimedAmplitudeEvent(
                    start_seconds, duration_seconds, fraction
                ))
            elif kind == 2:
                fraction = float(self._rng.uniform(0.0, thresholds.interruption_fraction))
                events.append(TimedAmplitudeEvent(
                    start_seconds, duration_seconds, fraction
                ))
            elif kind == 3:
                phase = int(self._rng.integers(0, 3))
                factors = [1.0, 1.0, 1.0]
                factors[phase] = float(self._rng.uniform(0.8, 1.2))
                unbalance_events.append(TimedUnbalanceEvent(
                    start_seconds,
                    duration_seconds,
                    tuple(factors),
                ))
            else:
                phase = int(self._rng.integers(0, 3))
                angles = [0.0, 0.0, 0.0]
                angles[phase] = float(self._rng.uniform(-10.0, 10.0))
                unbalance_events.append(TimedUnbalanceEvent(
                    start_seconds,
                    duration_seconds,
                    phase_delta_deg=tuple(angles),
                ))

            cursor += duration_cycles
            if remaining_events:
                max_recovery = total_cycles - cursor - (2 * remaining_events - 1)
                if max_recovery < 1:
                    raise ValueError(
                        "duration_seconds is too short for the requested recovery cycles"
                    )
                recovery = int(self._rng.integers(1, min(2, max_recovery) + 1))
                cursor += recovery

        disturbances: list[Disturbance] = [
            HarmonicDisturbance(
                order=configured.order,
                amplitude_ratio=configured.amplitude_ratio,
                phase_deg=configured.phase_deg,
                affected_channels=configured.affected_channels,
            )
            for configured in self.settings.disturbances
        ]
        if events:
            disturbances.append(AmplitudeDisturbance(events))
        if unbalance_events:
            disturbances.append(UnbalanceDisturbance(unbalance_events))

        if (
            "HARMONICS" in self.settings.features.enabled_analyzers
            and self.effective_harmonic_max >= 2
        ):
            order = int(self._rng.integers(2, self.effective_harmonic_max + 1))
            ratio = float(self._rng.uniform(0.005, 0.05))
            phase = float(self._rng.uniform(-180.0, 180.0))
            disturbances.append(
                HarmonicDisturbance(order, ratio, phase)
            )
        if "TRANSIENTS" in self.settings.features.enabled_analyzers:
            start_cycle = int(self._rng.integers(2, max(2, total_cycles - 2)))
            start_seconds = start_cycle * self._cycle_samples / self.settings.sampling.sample_rate
            duration_seconds = min(
                0.02,
                max(0.0, self.duration_seconds - start_seconds),
            )
            if duration_seconds > 0:
                disturbances.append(
                    TransientDisturbance(
                        (
                            TimedTransientEvent(
                                start_seconds=start_seconds,
                                duration_seconds=duration_seconds,
                                peak_fraction=0.35,
                            ),
                        )
                    )
                )
        if "MAINS_SIGNALING" in self.settings.features.enabled_analyzers:
            disturbances.append(
                SignalingCarrierDisturbance(
                    self.settings.features.signaling_frequencies_hz
                )
            )
        return tuple(disturbances)

    def _create_current_disturbances(self) -> tuple[CurrentDisturbance, ...]:
        if "INRUSH" not in self.settings.features.enabled_analyzers:
            return ()
        total_cycles = self._sample_count // self._cycle_samples
        if total_cycles < 12:
            return ()
        start_cycle = int(self._rng.integers(2, max(2, total_cycles - 10)))
        start_seconds = start_cycle * self._cycle_samples / self.settings.sampling.sample_rate
        duration_seconds = min(
            10.0 / self.settings.scenario.fundamental_frequency_hz,
            max(0.0, self.duration_seconds - start_seconds),
        )
        if duration_seconds <= 0:
            return ()
        return (
            CurrentInrushDisturbance(
                (
                    TimedInrushEvent(
                        start_seconds=start_seconds,
                        duration_seconds=duration_seconds,
                        surge_multiplier=4.0,
                    ),
                )
            ),
        )


RandomScenario = RandomScenarioSource
