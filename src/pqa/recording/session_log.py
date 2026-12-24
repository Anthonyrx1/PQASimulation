"""Single-writer JSONL/CSV sink for analysis results and separate metadata."""

from __future__ import annotations

import csv
import json
import time
import uuid
from dataclasses import asdict, is_dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Mapping, TextIO

from pqa.domain.ports import SinkPort
from pqa.domain.results import (
    AnalysisBatch,
    AnalysisCapture,
    AnalysisEvent,
    AnalysisRecord,
)


_CSV_FIELDS = (
    "row_type",
    "metadata",
    "batch_flags",
    "dropped_records",
    "analyzer",
    "quantity",
    "channel",
    "harmonic_order",
    "value",
    "global_start_sample_index",
    "sample_count",
    "record_flags",
    "kind",
    "affected_channels",
    "extreme_value",
    "reference_value",
    "start_sample_index",
    "end_sample_index",
    "status",
    "event_flags",
    "frequency_hz",
    "capture_analyzer",
    "capture_kind",
    "capture_channel",
    "trigger_sample_index",
    "capture_sample_rate",
    "capture_start_sample_index",
    "capture_samples",
)


def _jsonable(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Path):
        return str(value)
    if is_dataclass(value):
        return asdict(value)
    if hasattr(value, "item") and callable(value.item):
        return value.item()
    raise TypeError(f"Metadata value of type {type(value).__name__} is not JSON serializable")


def _record_data(record: AnalysisRecord) -> dict[str, Any]:
    return {
        "analyzer": record.analyzer.value,
        "quantity": record.quantity.value,
        "channel": record.channel.value,
        "harmonic_order": record.harmonic_order,
        "value": record.value,
        "global_start_sample_index": record.global_start_sample_index,
        "sample_count": record.sample_count,
        "flags": int(record.flags),
        "frequency_hz": record.frequency_hz,
    }


def _event_data(event: AnalysisEvent) -> dict[str, Any]:
    return {
        "kind": event.kind.value,
        "affected_channels": [channel.value for channel in event.affected_channels],
        "extreme_value": event.extreme_value,
        "reference_value": event.reference_value,
        "start_sample_index": event.start_sample_index,
        "end_sample_index": event.end_sample_index,
        "status": event.status.value,
        "flags": int(event.flags),
    }


def _capture_data(capture: AnalysisCapture) -> dict[str, Any]:
    return {
        "analyzer": capture.analyzer.value,
        "kind": capture.kind.value,
        "channel": capture.channel.value,
        "start_sample_index": capture.start_sample_index,
        "trigger_sample_index": capture.trigger_sample_index,
        "sample_rate": capture.sample_rate,
        "samples": list(capture.samples),
    }


class SessionLog(SinkPort):
    """Persist all batches in JSON Lines or CSV without sharing batch metadata."""

    def __init__(
        self,
        path: str | Path,
        metadata: Mapping[str, Any] | None = None,
        *,
        format: str | None = None,
    ) -> None:
        self.path = Path(path)
        selected_format = (format or self.path.suffix.lstrip(".") or "jsonl").lower()
        if selected_format not in ("jsonl", "csv"):
            raise ValueError("format must be 'jsonl' or 'csv'")
        self.format = selected_format
        self.metadata: dict[str, Any] = {
            "session_id": str(uuid.uuid4()),
            "session_start_time": time.time(),
        }
        if metadata is not None:
            self.metadata.update(dict(metadata))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._stream: TextIO = self.path.open(
            "w",
            encoding="utf-8",
            newline="",
        )
        self._metadata_written = False
        self._closed = False
        self._csv_writer = (
            csv.DictWriter(self._stream, fieldnames=_CSV_FIELDS, extrasaction="raise")
            if self.format == "csv"
            else None
        )
        if self._csv_writer is not None:
            self._csv_writer.writeheader()
            self._stream.flush()

    def add_metadata(self, values: Mapping[str, Any]) -> None:
        if self._closed:
            raise RuntimeError("session log is closed")
        if self._metadata_written:
            raise RuntimeError("session metadata cannot change after logging begins")
        self.metadata.update(dict(values))

    def write(self, batch: AnalysisBatch) -> None:
        if self._closed:
            raise RuntimeError("cannot write to a closed session log")
        if not isinstance(batch, AnalysisBatch):
            raise TypeError("batch must be AnalysisBatch")
        self._write_metadata()
        if self.format == "jsonl":
            payload = {
                "type": "batch",
                "flags": int(batch.flags),
                "dropped_records": batch.dropped_records,
                "records": [_record_data(record) for record in batch.records],
                "events": [_event_data(event) for event in batch.events],
                "captures": [_capture_data(capture) for capture in batch.captures],
            }
            self._stream.write(json.dumps(payload, allow_nan=False) + "\n")
        else:
            self._write_csv_batch(batch)
        self._stream.flush()

    def _write_metadata(self) -> None:
        if self._metadata_written:
            return
        serialized = json.dumps(self.metadata, default=_jsonable, allow_nan=False)
        if self.format == "jsonl":
            self._stream.write(
                json.dumps(
                    {"type": "session_metadata", "metadata": json.loads(serialized)},
                    allow_nan=False,
                )
                + "\n"
            )
        else:
            self._write_csv_row({"row_type": "session_metadata", "metadata": serialized})
        self._metadata_written = True

    def _write_csv_batch(self, batch: AnalysisBatch) -> None:
        self._write_csv_row({
            "row_type": "batch",
            "batch_flags": int(batch.flags),
            "dropped_records": batch.dropped_records,
        })
        for record in batch.records:
            data = _record_data(record)
            data["record_flags"] = data.pop("flags")
            self._write_csv_row({"row_type": "record", **data})
        for event in batch.events:
            data = _event_data(event)
            data["affected_channels"] = json.dumps(data["affected_channels"])
            data["event_flags"] = data.pop("flags")
            self._write_csv_row({"row_type": "event", **data})
        for capture in batch.captures:
            data = _capture_data(capture)
            data["capture_samples"] = json.dumps(data.pop("samples"))
            data["capture_analyzer"] = data.pop("analyzer")
            data["capture_kind"] = data.pop("kind")
            data["capture_channel"] = data.pop("channel")
            data["capture_sample_rate"] = data.pop("sample_rate")
            data["capture_start_sample_index"] = data.pop("start_sample_index")
            data["trigger_sample_index"] = data.pop("trigger_sample_index")
            self._write_csv_row({"row_type": "capture", **data})

    def _write_csv_row(self, row: Mapping[str, Any]) -> None:
        assert self._csv_writer is not None
        self._csv_writer.writerow(dict(row))

    def flush(self) -> None:
        if self._closed:
            raise RuntimeError("session log is closed")
        self._stream.flush()

    def close(self) -> None:
        if self._closed:
            return
        try:
            try:
                self._stream.flush()
            finally:
                self._stream.close()
        finally:
            self._closed = True

    def __enter__(self) -> SessionLog:
        if self._closed:
            raise RuntimeError("session log is closed")
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()