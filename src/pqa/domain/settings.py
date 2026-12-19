from dataclasses import dataclass, field
from typing import Tuple


def _finite_float(value: object, name: str) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number") from exc
    if result != result or result in (float("inf"), float("-inf")):
        raise ValueError(f"{name} must be finite")
    return result


@dataclass(frozen=True, slots=True)
class NominalSettings:
    voltage_rms_l_n: float = 120.0
    current_rms: float = 10.0

    def __post_init__(self) -> None:
        voltage = _finite_float(self.voltage_rms_l_n, "voltage_rms_l_n")
        current = _finite_float(self.current_rms, "current_rms")
        if voltage <= 0:
            raise ValueError("voltage_rms_l_n must be positive")
        if current <= 0:
            raise ValueError("current_rms must be positive")
        object.__setattr__(self, "voltage_rms_l_n", voltage)
        object.__setattr__(self, "current_rms", current)

    @property
    def nominal_voltage_rms(self) -> float:
        return self.voltage_rms_l_n

    @property
    def nominal_current_rms(self) -> float:
        return self.current_rms


@dataclass(frozen=True, slots=True)
class SamplingSettings:
    sample_rate: float
    block_size: int

    def __post_init__(self) -> None:
        rate = _finite_float(self.sample_rate, "sample_rate")
        if rate <= 0:
            raise ValueError("sample_rate must be positive")
        if isinstance(self.block_size, bool) or not isinstance(self.block_size, int):
            raise ValueError("block_size must be an integer")
        if self.block_size <= 0:
            raise ValueError("block_size must be positive")
        object.__setattr__(self, "sample_rate", rate)


@dataclass(frozen=True, slots=True)
class ScenarioSettings:
    fundamental_frequency_hz: float = 60.0
    voltage_rms_l_n: float = 120.0
    voltage_phase_offsets_deg: Tuple[float, float, float] = (0.0, -120.0, 120.0)
    current_rms: float = 10.0
    current_phase_offsets_deg: Tuple[float, float, float] = (0.0, -120.0, 120.0)

    def __post_init__(self) -> None:
        frequency = _finite_float(self.fundamental_frequency_hz, "fundamental_frequency_hz")
        voltage = _finite_float(self.voltage_rms_l_n, "voltage_rms_l_n")
        current = _finite_float(self.current_rms, "current_rms")
        if frequency <= 0:
            raise ValueError("fundamental_frequency_hz must be positive")
        if voltage <= 0:
            raise ValueError("voltage_rms_l_n must be positive")
        if current <= 0:
            raise ValueError("current_rms must be positive")
        voltage_offsets = self._validate_offsets(self.voltage_phase_offsets_deg, "voltage_phase_offsets_deg")
        current_offsets = self._validate_offsets(self.current_phase_offsets_deg, "current_phase_offsets_deg")
        object.__setattr__(self, "fundamental_frequency_hz", frequency)
        object.__setattr__(self, "voltage_rms_l_n", voltage)
        object.__setattr__(self, "current_rms", current)
        object.__setattr__(self, "voltage_phase_offsets_deg", voltage_offsets)
        object.__setattr__(self, "current_phase_offsets_deg", current_offsets)

    @staticmethod
    def _validate_offsets(value: object, name: str) -> Tuple[float, float, float]:
        if not isinstance(value, (tuple, list)) or len(value) != 3:
            raise ValueError(f"{name} must contain exactly three phase offsets")
        offsets = tuple(_finite_float(item, name) for item in value)
        return offsets

    @property
    def fundamental_voltage_rms(self) -> float:
        return self.voltage_rms_l_n

    @property
    def fundamental_frequency(self) -> float:
        return self.fundamental_frequency_hz

    @property
    def voltage_rms(self) -> float:
        return self.voltage_rms_l_n


@dataclass(frozen=True, slots=True)
class HarmonicSettings:
    order: int = 5
    amplitude_ratio: float = 0.0
    phase_deg: float = 0.0
    affected_channels: Tuple[str, ...] = ("L1", "L2", "L3")
    H5_ratio: float | None = None

    def __post_init__(self) -> None:
        if isinstance(self.order, bool) or not isinstance(self.order, int):
            raise ValueError("harmonic order must be an integer")
        if self.order < 2:
            raise ValueError("harmonic order must be at least 2")
        ratio = _finite_float(self.amplitude_ratio, "amplitude_ratio")
        if self.H5_ratio is not None:
            h5_ratio = _finite_float(self.H5_ratio, "H5_ratio")
            if h5_ratio < 0:
                raise ValueError("H5_ratio must be non-negative")
            if ratio != 0.0 and h5_ratio != ratio:
                raise ValueError("H5_ratio and amplitude_ratio must match when both are set")
            ratio = h5_ratio
        phase = _finite_float(self.phase_deg, "phase_deg")
        if ratio < 0:
            raise ValueError("amplitude_ratio must be non-negative")
        channels = tuple(str(channel).upper() for channel in self.affected_channels)
        if not channels:
            raise ValueError("affected_channels must not be empty")
        if any(channel not in ("L1", "L2", "L3") for channel in channels):
            raise ValueError("affected_channels must contain only L1, L2, and L3")
        if len(set(channels)) != len(channels):
            raise ValueError("affected_channels must not contain duplicates")
        object.__setattr__(self, "amplitude_ratio", ratio)
        object.__setattr__(self, "H5_ratio", ratio if self.H5_ratio is not None else None)
        object.__setattr__(self, "phase_deg", phase)
        object.__setattr__(self, "affected_channels", channels)

@dataclass(frozen=True, slots=True)
class PQASettings:
    nominal: NominalSettings = field(default_factory=NominalSettings)
    sampling: SamplingSettings = field(default_factory=lambda: SamplingSettings(60_000.0, 512))
    scenario: ScenarioSettings = field(default_factory=ScenarioSettings)
    disturbances: Tuple[HarmonicSettings, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if not isinstance(self.nominal, NominalSettings):
            raise TypeError("nominal must be NominalSettings")
        if not isinstance(self.sampling, SamplingSettings):
            raise TypeError("sampling must be SamplingSettings")
        if not isinstance(self.scenario, ScenarioSettings):
            raise TypeError("scenario must be ScenarioSettings")
        disturbances = tuple(self.disturbances)
        object.__setattr__(self, "disturbances", disturbances)


NominalElectricalSettings = NominalSettings
GeneratorSettings = PQASettings
FifthHarmonicSettings = HarmonicSettings