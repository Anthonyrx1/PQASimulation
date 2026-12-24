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
    fundamental_frequency_hz: float = 60.0

    def __post_init__(self) -> None:
        voltage = _finite_float(self.voltage_rms_l_n, "voltage_rms_l_n")
        current = _finite_float(self.current_rms, "current_rms")
        if voltage <= 0:
            raise ValueError("voltage_rms_l_n must be positive")
        if current <= 0:
            raise ValueError("current_rms must be positive")
        object.__setattr__(self, "voltage_rms_l_n", voltage)
        object.__setattr__(self, "current_rms", current)
        frequency = _finite_float(self.fundamental_frequency_hz, "fundamental_frequency_hz")
        if frequency <= 0:
            raise ValueError("fundamental_frequency_hz must be positive")
        object.__setattr__(self, "fundamental_frequency_hz", frequency)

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
class ThresholdSettings:
    dip_fraction: float = 0.90
    swell_fraction: float = 1.10
    interruption_fraction: float = 0.10
    hysteresis_fraction: float = 0.02
    transient_fraction: float = 0.20
    inrush_multiplier: float = 2.0

    def __post_init__(self) -> None:
        dip = _finite_float(self.dip_fraction, "dip_fraction")
        swell = _finite_float(self.swell_fraction, "swell_fraction")
        interruption = _finite_float(self.interruption_fraction, "interruption_fraction")
        hysteresis = _finite_float(self.hysteresis_fraction, "hysteresis_fraction")
        transient = _finite_float(self.transient_fraction, "transient_fraction")
        inrush = _finite_float(self.inrush_multiplier, "inrush_multiplier")
        if not 0 < dip < 1:
            raise ValueError("dip_fraction must be between 0 and 1")
        if swell <= 1:
            raise ValueError("swell_fraction must exceed 1")
        if not 0 < interruption < dip:
            raise ValueError("interruption_fraction must be positive and below dip_fraction")
        if not 0 <= hysteresis < 1:
            raise ValueError("hysteresis_fraction must be in [0, 1)")
        if transient <= 0:
            raise ValueError("transient_fraction must be positive")
        if inrush <= 1:
            raise ValueError("inrush_multiplier must exceed 1")
        object.__setattr__(self, "dip_fraction", dip)
        object.__setattr__(self, "swell_fraction", swell)
        object.__setattr__(self, "interruption_fraction", interruption)
        object.__setattr__(self, "hysteresis_fraction", hysteresis)
        object.__setattr__(self, "transient_fraction", transient)
        object.__setattr__(self, "inrush_multiplier", inrush)


@dataclass(frozen=True, slots=True)
class FlickerSettings:
    pst_interval_seconds: float = 600.0
    plt_window_seconds: float = 7200.0
    nominal_voltage_v: float = 120.0
    nominal_frequency_hz: float = 60.0

    def __post_init__(self) -> None:
        pst = _finite_float(self.pst_interval_seconds, "pst_interval_seconds")
        plt = _finite_float(self.plt_window_seconds, "plt_window_seconds")
        voltage = _finite_float(self.nominal_voltage_v, "nominal_voltage_v")
        frequency = _finite_float(self.nominal_frequency_hz, "nominal_frequency_hz")
        if pst <= 0:
            raise ValueError("pst_interval_seconds must be positive")
        if plt < pst:
            raise ValueError("plt_window_seconds must be at least pst_interval_seconds")
        if voltage <= 0:
            raise ValueError("nominal_voltage_v must be positive")
        if frequency <= 0:
            raise ValueError("nominal_frequency_hz must be positive")
        object.__setattr__(self, "pst_interval_seconds", pst)
        object.__setattr__(self, "plt_window_seconds", plt)
        object.__setattr__(self, "nominal_voltage_v", voltage)
        object.__setattr__(self, "nominal_frequency_hz", frequency)


@dataclass(frozen=True, slots=True)
class FeatureSettings:
    enabled_analyzers: Tuple[str, ...] = (
        "VOLTS_AMPS_HERTZ",
        "HARMONICS",
        "UNBALANCE",
        "VOLTAGE_EVENTS",
        "FLICKER",
        "TRANSIENTS",
        "INRUSH",
        "MAINS_SIGNALING",
        "POWER_ENERGY",
    )
    h_max: int = 50
    tracking_minimum_fraction_of_u_din: float = 0.10
    output_capacity: int = 1000
    flicker: FlickerSettings = field(default_factory=FlickerSettings)
    signaling_frequencies_hz: Tuple[float, ...] = (1000.0,)

    def __post_init__(self) -> None:
        analyzers = tuple(str(name).upper() for name in self.enabled_analyzers)
        if not analyzers:
            raise ValueError("enabled_analyzers must not be empty")
        if len(set(analyzers)) != len(analyzers):
            raise ValueError("enabled_analyzers must not contain duplicates")
        if isinstance(self.h_max, bool) or not isinstance(self.h_max, int):
            raise ValueError("h_max must be an integer")
        if self.h_max < 1 or self.h_max > 50:
            raise ValueError("h_max must be in [1, 50]")
        tracking = _finite_float(
            self.tracking_minimum_fraction_of_u_din,
            "tracking_minimum_fraction_of_u_din",
        )
        if tracking <= 0:
            raise ValueError("tracking_minimum_fraction_of_u_din must be positive")
        if isinstance(self.output_capacity, bool) or not isinstance(self.output_capacity, int):
            raise ValueError("output_capacity must be an integer")
        if self.output_capacity <= 0:
            raise ValueError("output_capacity must be positive")
        if not isinstance(self.flicker, FlickerSettings):
            raise TypeError("flicker must be FlickerSettings")
        frequencies = tuple(
            _finite_float(value, "signaling_frequencies_hz")
            for value in self.signaling_frequencies_hz
        )
        if not frequencies:
            raise ValueError("signaling_frequencies_hz must not be empty")
        if any(value <= 0 for value in frequencies):
            raise ValueError("signaling frequencies must be positive")
        object.__setattr__(self, "signaling_frequencies_hz", frequencies)
        object.__setattr__(self, "enabled_analyzers", analyzers)
        object.__setattr__(self, "tracking_minimum_fraction_of_u_din", tracking)


@dataclass(frozen=True, slots=True)
class PQASettings:
    nominal: NominalSettings = field(default_factory=NominalSettings)
    sampling: SamplingSettings = field(default_factory=lambda: SamplingSettings(60_000.0, 512))
    scenario: ScenarioSettings = field(default_factory=ScenarioSettings)
    disturbances: Tuple[HarmonicSettings, ...] = field(default_factory=tuple)
    thresholds: ThresholdSettings = field(default_factory=ThresholdSettings)
    features: FeatureSettings = field(default_factory=FeatureSettings)

    def __post_init__(self) -> None:
        if not isinstance(self.nominal, NominalSettings):
            raise TypeError("nominal must be NominalSettings")
        if not isinstance(self.sampling, SamplingSettings):
            raise TypeError("sampling must be SamplingSettings")
        if not isinstance(self.scenario, ScenarioSettings):
            raise TypeError("scenario must be ScenarioSettings")
        if not isinstance(self.thresholds, ThresholdSettings):
            raise TypeError("thresholds must be ThresholdSettings")
        if not isinstance(self.features, FeatureSettings):
            raise TypeError("features must be FeatureSettings")
        disturbances = tuple(self.disturbances)
        object.__setattr__(self, "disturbances", disturbances)


NominalElectricalSettings = NominalSettings
GeneratorSettings = PQASettings
FifthHarmonicSettings = HarmonicSettings