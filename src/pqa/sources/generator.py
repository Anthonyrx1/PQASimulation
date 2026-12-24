from collections.abc import Iterable

import numpy as np

from pqa.domain.ports import SignalSource
from pqa.domain.settings import (
    HarmonicSettings,
    PQASettings,
    SamplingSettings,
    ScenarioSettings,
)
from pqa.domain.signal import SampleBlock
from pqa.sources.disturbances.base import Disturbance
from pqa.sources.disturbances.base import CurrentDisturbance
from pqa.sources.disturbances.harmonics import HarmonicDisturbance


class WaveformGenerator:
    """Deterministic, single-producer fundamental and disturbance waveform source."""

    def __init__(
        self,
        settings: PQASettings | ScenarioSettings,
        disturbances: Iterable[Disturbance] | SamplingSettings | None = None,
        session_start_time: float = 0.0,
        *,
        sampling: SamplingSettings | None = None,
        scenario: ScenarioSettings | None = None,
        current_disturbances: Iterable[CurrentDisturbance] | None = None,
    ) -> None:
        if isinstance(settings, PQASettings):
            self._settings = settings
            if sampling is not None or scenario is not None:
                raise ValueError("sampling and scenario may not override PQASettings")
            disturbance_items = settings.disturbances if disturbances is None else disturbances
        elif isinstance(settings, ScenarioSettings):
            if sampling is None:
                raise ValueError("SamplingSettings is required with ScenarioSettings")
            self._settings = PQASettings(
                sampling=sampling,
                scenario=settings,
            )
            disturbance_items = disturbances
        elif isinstance(settings, SamplingSettings) and isinstance(scenario, ScenarioSettings):
            self._settings = PQASettings(sampling=settings, scenario=scenario)
            disturbance_items = disturbances
        else:
            raise TypeError("settings must be PQASettings or ScenarioSettings")

        if disturbance_items is None:
            disturbance_items = ()
        if isinstance(disturbance_items, SamplingSettings):
            disturbance_items = ()
        else:
            disturbance_items = tuple(disturbance_items)
        converted_disturbances = []
        for disturbance in disturbance_items:
            if isinstance(disturbance, HarmonicSettings):
                disturbance = HarmonicDisturbance(
                    order=disturbance.order,
                    amplitude_ratio=disturbance.amplitude_ratio,
                    phase_deg=disturbance.phase_deg,
                    affected_channels=disturbance.affected_channels,
                )
            if not hasattr(disturbance, "apply"):
                raise TypeError("each disturbance must implement apply(...)")
            converted_disturbances.append(disturbance)

        if not np.isfinite(session_start_time):
            raise ValueError("session_start_time must be finite")
        self._disturbances = tuple(converted_disturbances)
        self._current_disturbances = tuple(current_disturbances or ())
        if any(not hasattr(disturbance, "apply") for disturbance in self._current_disturbances):
            raise TypeError("each current disturbance must implement apply(...)")
        self._next_index = 0
        self.session_start_time = float(session_start_time)

    @property
    def settings(self) -> PQASettings:
        return self._settings

    @property
    def next_index(self) -> int:
        return self._next_index

    def reset(self) -> None:
        self._next_index = 0

    def next_block(self) -> SampleBlock | None:
        scenario = self._settings.scenario
        sampling = self._settings.sampling
        block_size = sampling.block_size
        n = self._next_index + np.arange(block_size, dtype=np.float64)
        t = n / float(sampling.sample_rate)

        voltage_peak = float(scenario.voltage_rms_l_n) * np.sqrt(2.0)
        voltage_frequency = 2.0 * np.pi * float(scenario.fundamental_frequency_hz)
        voltage_l1 = voltage_peak * np.sin(voltage_frequency * t)
        voltage_l2 = voltage_peak * np.sin(
            voltage_frequency * t + np.deg2rad(scenario.voltage_phase_offsets_deg[1])
        )
        voltage_l3 = voltage_peak * np.sin(
            voltage_frequency * t + np.deg2rad(scenario.voltage_phase_offsets_deg[2])
        )
        l1_offset = np.deg2rad(scenario.voltage_phase_offsets_deg[0])
        voltage_l1 = voltage_peak * np.sin(voltage_frequency * t + l1_offset)

        for disturbance in self._disturbances:
            additions = disturbance.apply(
                n=n,
                sample_rate=sampling.sample_rate,
                fundamental_frequency_hz=scenario.fundamental_frequency_hz,
                fundamental_voltage_rms=scenario.voltage_rms_l_n,
                fundamental_phase_offsets_deg=scenario.voltage_phase_offsets_deg,
            )
            if len(additions) != 3:
                raise ValueError("a disturbance must return three voltage channel arrays")
            voltage_l1 = voltage_l1 + np.asarray(additions[0], dtype=np.float64)
            voltage_l2 = voltage_l2 + np.asarray(additions[1], dtype=np.float64)
            voltage_l3 = voltage_l3 + np.asarray(additions[2], dtype=np.float64)

        # This is an explicitly configured simulation assumption, independent of voltage.
        current_peak = float(scenario.current_rms) * np.sqrt(2.0)
        current_l1 = current_peak * np.sin(
            voltage_frequency * t + np.deg2rad(scenario.current_phase_offsets_deg[0])
        )
        current_l2 = current_peak * np.sin(
            voltage_frequency * t + np.deg2rad(scenario.current_phase_offsets_deg[1])
        )
        current_l3 = current_peak * np.sin(
            voltage_frequency * t + np.deg2rad(scenario.current_phase_offsets_deg[2])
        )
        for disturbance in self._current_disturbances:
            additions = disturbance.apply(
                n=n,
                sample_rate=sampling.sample_rate,
                fundamental_frequency_hz=scenario.fundamental_frequency_hz,
                nominal_current_rms=scenario.current_rms,
                fundamental_phase_offsets_deg=scenario.current_phase_offsets_deg,
            )
            if len(additions) != 3:
                raise ValueError("a current disturbance must return three current channel arrays")
            current_l1 = current_l1 + np.asarray(additions[0], dtype=np.float64)
            current_l2 = current_l2 + np.asarray(additions[1], dtype=np.float64)
            current_l3 = current_l3 + np.asarray(additions[2], dtype=np.float64)

        block = SampleBlock(
            voltage_l1=np.array(voltage_l1, dtype=np.float64, copy=True, order="C"),
            voltage_l2=np.array(voltage_l2, dtype=np.float64, copy=True, order="C"),
            voltage_l3=np.array(voltage_l3, dtype=np.float64, copy=True, order="C"),
            current_l1=np.array(current_l1, dtype=np.float64, copy=True, order="C"),
            current_l2=np.array(current_l2, dtype=np.float64, copy=True, order="C"),
            current_l3=np.array(current_l3, dtype=np.float64, copy=True, order="C"),
            neutral_current=None,
            sample_rate=sampling.sample_rate,
            first_sample_index=self._next_index,
            session_start_time=self.session_start_time,
        )
        self._next_index += block_size
        return block


WaveformSource = WaveformGenerator