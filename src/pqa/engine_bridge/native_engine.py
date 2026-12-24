from __future__ import annotations

from typing import Any

from pqa.domain.results import (
    AnalysisBatch,
    AnalysisCapture,
    AnalysisEvent,
    AnalysisRecord,
    AnalyzerId,
    ChannelId,
    EventKind,
    EventStatus,
    QualityFlags,
    QuantityId,
)
from pqa.domain.signal import SampleBlock

try:
    import pqa._native as _native
except ImportError as exc:
    _native = None
    _IMPORT_ERROR = exc
else:
    _IMPORT_ERROR = None


def _enum_by_name(enum_type: type, name: str) -> Any:
    try:
        return enum_type[name]
    except KeyError as exc:
        raise ValueError(f"Unknown native enum value: {name}") from exc


class NativeEngine:
    def __init__(self, config: dict[str, Any]) -> None:
        if _native is None:
            raise RuntimeError("pqa._native is not built") from _IMPORT_ERROR
        self._engine = _native.create_engine(config)

    def process(self, block: SampleBlock) -> AnalysisBatch:
        if not isinstance(block, SampleBlock):
            raise TypeError("block must be a SampleBlock")
        payload = self._engine.process_block({
            "voltage_l1": block.voltage_l1,
            "voltage_l2": block.voltage_l2,
            "voltage_l3": block.voltage_l3,
            "current_l1": block.current_l1,
            "current_l2": block.current_l2,
            "current_l3": block.current_l3,
            "neutral_current": block.neutral_current,
            "sample_rate": block.sample_rate,
            "first_sample_index": block.first_sample_index,
        })
        return _copy_batch(payload)

    def process_block(self, block: SampleBlock) -> AnalysisBatch:
        return self.process(block)

    def flush(self) -> AnalysisBatch:
        return _copy_batch(self._engine.flush())

    def reset(self) -> None:
        self._engine.reset()


def _copy_batch(payload: dict[str, Any]) -> AnalysisBatch:
    records = tuple(
        AnalysisRecord(
            analyzer=_enum_by_name(AnalyzerId, str(record["analyzer"])),
            quantity=_enum_by_name(QuantityId, str(record["quantity"])),
            channel=_enum_by_name(ChannelId, str(record["channel"])),
            harmonic_order=record["harmonic_order"],
            value=float(record["value"]),
            global_start_sample_index=int(record["global_start_sample_index"]),
            sample_count=int(record["sample_count"]),
            flags=QualityFlags(int(record["flags"])),
            frequency_hz=(
                float(record["frequency_hz"])
                if record.get("frequency_hz") is not None
                else None
            ),
        )
        for record in payload["records"]
    )
    events = tuple(
        AnalysisEvent(
            kind=_enum_by_name(EventKind, str(event["kind"])),
            affected_channels=tuple(
                ChannelId(channel)
                for channel in event["affected_channels"]
            ),
            extreme_value=float(event["extreme_value"]),
            reference_value=float(event["reference_value"]),
            start_sample_index=int(event["start_sample_index"]),
            end_sample_index=event["end_sample_index"],
            status=_enum_by_name(EventStatus, str(event["status"])),
            flags=QualityFlags(int(event["flags"])),
        )
        for event in payload["events"]
    )
    captures = tuple(
        AnalysisCapture(
            analyzer=_enum_by_name(AnalyzerId, str(capture["analyzer"])),
            kind=_enum_by_name(EventKind, str(capture["kind"])),
            channel=_enum_by_name(ChannelId, str(capture["channel"])),
            start_sample_index=int(capture["start_sample_index"]),
            trigger_sample_index=int(capture["trigger_sample_index"]),
            sample_rate=float(capture["sample_rate"]),
            samples=tuple(float(value) for value in capture["samples"]),
        )
        for capture in payload.get("captures", ())
    )
    return AnalysisBatch(
        records=records,
        events=events,
        dropped_records=int(payload["dropped_records"]),
        flags=QualityFlags(int(payload["flags"])),
        captures=captures,
    )