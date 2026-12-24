from dataclasses import dataclass
from enum import Enum, IntFlag
from typing import Optional, Tuple


class QualityFlags(IntFlag):
    NONE = 0
    LOW_SIGNAL = 1 << 0
    UNSYNCHRONIZED = 1 << 1
    TRACKING_LOST = 1 << 2
    DISCONTINUITY = 1 << 3
    INCOMPLETE = 1 << 4
    DROPPED_RECORDS = 1 << 5


class AnalyzerId(str, Enum):
    RMS = "RMS"
    HARMONICS = "HARMONICS"
    UNBALANCE = "UNBALANCE"
    VOLTAGE_EVENTS = "VOLTAGE_EVENTS"
    FREQUENCY = "FREQUENCY"
    FLICKER = "FLICKER"
    TRANSIENTS = "TRANSIENTS"
    INRUSH = "INRUSH"
    MAINS_SIGNALING = "MAINS_SIGNALING"
    POWER_ENERGY = "POWER_ENERGY"


class QuantityId(str, Enum):
    VOLTAGE_RMS = "VOLTAGE_RMS"
    CURRENT_RMS = "CURRENT_RMS"
    VOLTAGE_PEAK = "VOLTAGE_PEAK"
    CURRENT_PEAK = "CURRENT_PEAK"
    CREST_FACTOR = "CREST_FACTOR"
    FUNDAMENTAL_FREQUENCY = "FUNDAMENTAL_FREQUENCY"
    FLICKER_PST = "FLICKER_PST"
    FLICKER_PLT = "FLICKER_PLT"
    MAINS_SIGNALING_VOLTAGE = "MAINS_SIGNALING_VOLTAGE"
    HARMONIC_MAGNITUDE = "HARMONIC_MAGNITUDE"
    THD = "THD"
    POSITIVE_SEQUENCE_RATIO = "POSITIVE_SEQUENCE_RATIO"
    NEGATIVE_SEQUENCE_RATIO = "NEGATIVE_SEQUENCE_RATIO"
    ZERO_SEQUENCE_RATIO = "ZERO_SEQUENCE_RATIO"
    ACTIVE_POWER = "ACTIVE_POWER"
    REACTIVE_POWER = "REACTIVE_POWER"
    APPARENT_POWER = "APPARENT_POWER"
    POWER_FACTOR = "POWER_FACTOR"
    DISTORTION_POWER = "DISTORTION_POWER"
    NEUTRAL_CURRENT_RMS = "NEUTRAL_CURRENT_RMS"
    ACTIVE_ENERGY = "ACTIVE_ENERGY"
    IMPORT_ENERGY = "IMPORT_ENERGY"
    EXPORT_ENERGY = "EXPORT_ENERGY"
    REACTIVE_ENERGY = "REACTIVE_ENERGY"


class ChannelId(str, Enum):
    L1 = "L1"
    L2 = "L2"
    L3 = "L3"
    NEUTRAL = "NEUTRAL"


class EventKind(str, Enum):
    DIP = "DIP"
    SWELL = "SWELL"
    INTERRUPTION = "INTERRUPTION"
    TRANSIENT = "TRANSIENT"
    INRUSH = "INRUSH"


class EventStatus(str, Enum):
    OPEN = "OPEN"
    CLOSED = "CLOSED"
    INCOMPLETE = "INCOMPLETE"


@dataclass(frozen=True, slots=True)
class AnalysisRecord:
    analyzer: AnalyzerId
    quantity: QuantityId
    channel: ChannelId
    harmonic_order: Optional[int]
    value: float
    global_start_sample_index: int
    sample_count: int
    flags: QualityFlags
    frequency_hz: Optional[float] = None


@dataclass(frozen=True, slots=True)
class AnalysisCapture:
    analyzer: AnalyzerId
    kind: EventKind
    channel: ChannelId
    start_sample_index: int
    trigger_sample_index: int
    sample_rate: float
    samples: Tuple[float, ...]


@dataclass(frozen=True, slots=True)
class AnalysisEvent:
    kind: EventKind
    affected_channels: Tuple[ChannelId, ...]
    extreme_value: float
    reference_value: float
    start_sample_index: int
    end_sample_index: Optional[int]
    status: EventStatus
    flags: QualityFlags


@dataclass(frozen=True, slots=True)
class AnalysisBatch:
    records: Tuple[AnalysisRecord, ...]
    events: Tuple[AnalysisEvent, ...]
    dropped_records: int
    flags: QualityFlags
    captures: Tuple[AnalysisCapture, ...] = ()


@dataclass(frozen=True, slots=True)
class SessionSummary:
    session_path: str
    session_id: str
    session_start_time: float | str | None
    input_mode: str
    input_file_path: str | None = None
    random_seed: int | None = None
    sample_rate: float | None = None
    diagnostics: Tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class QuantityStatistics:
    analyzer: AnalyzerId
    quantity: QuantityId
    channel: ChannelId
    harmonic_order: int | None
    frequency_hz: float | None
    count: int
    minimum: float
    maximum: float
    mean: float
    total: float
    flags: QualityFlags


@dataclass(frozen=True, slots=True)
class CaptureSummary:
    analyzer: AnalyzerId
    kind: EventKind
    channel: ChannelId
    start_sample_index: int
    trigger_sample_index: int
    sample_rate: float
    sample_count: int


@dataclass(frozen=True, slots=True)
class HistoricalSession:
    summary: SessionSummary
    statistics: Tuple[QuantityStatistics, ...]
    events: Tuple[AnalysisEvent, ...]
    captures: Tuple[CaptureSummary, ...]
    record_count: int
    event_count: int
    capture_count: int
    dropped_records: int
    diagnostics: Tuple[str, ...] = ()