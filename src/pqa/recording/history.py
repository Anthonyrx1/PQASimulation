"""Read historical session logs without retaining waveform samples."""

from __future__ import annotations

import csv
import json
import math
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

from pqa.domain.ports import HistoryReaderPort
from pqa.domain.results import (
    AnalysisEvent,
    AnalyzerId,
    CaptureSummary,
    ChannelId,
    EventKind,
    EventStatus,
    HistoricalSession,
    QuantityId,
    QuantityStatistics,
    QualityFlags,
    SessionSummary,
)


_CSV_ROW_FIELD_LIMIT = sys.maxsize
while True:
    try:
        csv.field_size_limit(_CSV_ROW_FIELD_LIMIT)
        break
    except OverflowError:
        _CSV_ROW_FIELD_LIMIT //= 10


@dataclass(slots=True)
class _Accumulator:
    count: int = 0
    minimum: float = math.inf
    maximum: float = -math.inf
    total: float = 0.0
    flags: QualityFlags = QualityFlags.NONE

    def add(self, value: float, flags: QualityFlags) -> None:
        self.count += 1
        self.minimum = min(self.minimum, value)
        self.maximum = max(self.maximum, value)
        self.total += value
        self.flags |= flags


def _skip_space(text: str, position: int) -> int:
    while position < len(text) and text[position].isspace():
        position += 1
    return position


def _scan_json_value(text: str, position: int) -> int:
    """Find a JSON value's end without decoding nested arrays into Python lists."""
    position = _skip_space(text, position)
    if position >= len(text):
        raise ValueError("missing JSON value")
    first = text[position]
    if first == '"':
        position += 1
        escaped = False
        while position < len(text):
            char = text[position]
            position += 1
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                return position
        raise ValueError("unterminated JSON string")
    if first in "[{":
        closers = ["}" if first == "{" else "]"]
        position += 1
        in_string = False
        escaped = False
        while position < len(text):
            char = text[position]
            position += 1
            if in_string:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    in_string = False
                continue
            if char == '"':
                in_string = True
            elif char == "{":
                closers.append("}")
            elif char == "[":
                closers.append("]")
            elif char in "}]":
                if not closers or char != closers.pop():
                    raise ValueError("unbalanced JSON value")
                if not closers:
                    return position
        raise ValueError("unterminated JSON array or object")
    while position < len(text) and text[position] not in ",]} \t\r\n":
        position += 1
    return position


def _object_items(text: str) -> Iterator[tuple[str, str]]:
    position = _skip_space(text, 0)
    if position >= len(text) or text[position] != "{":
        raise ValueError("expected JSON object")
    position += 1
    decoder = json.JSONDecoder()
    while True:
        position = _skip_space(text, position)
        if position >= len(text):
            raise ValueError("unterminated JSON object")
        if text[position] == "}":
            return
        key, key_end = decoder.raw_decode(text, position)
        if not isinstance(key, str):
            raise ValueError("object key must be a string")
        position = _skip_space(text, key_end)
        if position >= len(text) or text[position] != ":":
            raise ValueError("missing colon after JSON object key")
        value_start = _skip_space(text, position + 1)
        value_end = _scan_json_value(text, value_start)
        yield key, text[value_start:value_end]
        position = _skip_space(text, value_end)
        if position < len(text) and text[position] == ",":
            position += 1
        elif position < len(text) and text[position] == "}":
            return
        else:
            raise ValueError("expected comma or closing brace")


def _array_items(text: str) -> Iterator[str]:
    position = _skip_space(text, 0)
    if position >= len(text) or text[position] != "[":
        raise ValueError("expected JSON array")
    position += 1
    while True:
        position = _skip_space(text, position)
        if position >= len(text):
            raise ValueError("unterminated JSON array")
        if text[position] == "]":
            return
        value_end = _scan_json_value(text, position)
        yield text[position:value_end]
        position = _skip_space(text, value_end)
        if position < len(text) and text[position] == ",":
            position += 1
        elif position < len(text) and text[position] == "]":
            return
        else:
            raise ValueError("expected comma or closing bracket")


def _decode_float(value: Any) -> float:
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("non-finite numeric value")
    return result


def _decode_int(value: Any) -> int:
    if isinstance(value, bool):
        raise ValueError("boolean is not an integer field")
    result = int(value)
    if str(value).strip() not in (str(result), f"+{result}"):
        raise ValueError("invalid integer value")
    return result


def _summary_from_metadata(
    path: Path,
    metadata: dict[str, Any],
    diagnostics: list[str],
) -> SessionSummary:
    raw_start = metadata.get("session_start_time")
    if isinstance(raw_start, (int, float)) and not isinstance(raw_start, bool):
        try:
            start_time: float | str | None = _decode_float(raw_start)
        except (TypeError, ValueError, OverflowError):
            start_time = None
            diagnostics.append("invalid session_start_time metadata")
    elif isinstance(raw_start, str):
        start_time = raw_start
    else:
        start_time = None

    sample_rate: float | None = None
    if metadata.get("sample_rate") is not None:
        try:
            sample_rate = _decode_float(metadata["sample_rate"])
            if sample_rate <= 0:
                raise ValueError("sample_rate must be positive")
        except (TypeError, ValueError, OverflowError):
            diagnostics.append("invalid sample_rate metadata")
            sample_rate = None

    random_seed: int | None = None
    if metadata.get("random_seed") is not None:
        try:
            random_seed = _decode_int(metadata["random_seed"])
        except (TypeError, ValueError, OverflowError):
            diagnostics.append("invalid random_seed metadata")

    return SessionSummary(
        session_path=str(path),
        session_id=str(metadata.get("session_id") or path.stem),
        session_start_time=start_time,
        input_mode=str(metadata.get("input_mode") or "unknown"),
        input_file_path=(
            str(metadata["input_file_path"])
            if metadata.get("input_file_path") is not None
            else None
        ),
        random_seed=random_seed,
        sample_rate=sample_rate,
        diagnostics=tuple(diagnostics),
    )


def _fallback_summary(path: Path, diagnostics: list[str]) -> SessionSummary:
    return SessionSummary(
        session_path=str(path),
        session_id=path.stem,
        session_start_time=None,
        input_mode="unknown",
        diagnostics=tuple(diagnostics),
    )


def _timestamp_sort_value(summary: SessionSummary) -> float:
    value = summary.session_start_time
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
        except (ValueError, OverflowError):
            pass
    try:
        return Path(summary.session_path).stat().st_mtime
    except OSError:
        return 0.0


def _metadata_from_file(path: Path) -> tuple[dict[str, Any] | None, list[str]]:
    diagnostics: list[str] = []
    try:
        if path.suffix.lower() == ".jsonl":
            with path.open("r", encoding="utf-8") as stream:
                for line in stream:
                    if not line.strip():
                        continue
                    payload = json.loads(line)
                    if payload.get("type") != "session_metadata":
                        diagnostics.append("session metadata is not the first JSONL entry")
                        return None, diagnostics
                    metadata = payload.get("metadata")
                    if not isinstance(metadata, dict):
                        diagnostics.append("invalid session metadata object")
                        return None, diagnostics
                    return metadata, diagnostics
            diagnostics.append("empty log or missing session metadata")
            return None, diagnostics

        with path.open("r", encoding="utf-8", newline="") as stream:
            rows = csv.DictReader(stream)
            first = next(rows, None)
            if first is None:
                diagnostics.append("empty log or missing session metadata")
                return None, diagnostics
            if first.get("row_type") != "session_metadata":
                diagnostics.append("session metadata is not the first CSV row")
                return None, diagnostics
            metadata = json.loads(first.get("metadata") or "{}")
            if not isinstance(metadata, dict):
                diagnostics.append("invalid session metadata object")
                return None, diagnostics
            return metadata, diagnostics
    except (OSError, UnicodeError, csv.Error, json.JSONDecodeError, AttributeError) as exc:
        diagnostics.append(f"unable to read session metadata: {exc}")
        return None, diagnostics


def _flags(value: Any) -> QualityFlags:
    return QualityFlags(_decode_int(value or 0))


def _parse_record(value: dict[str, Any]) -> tuple[tuple[Any, ...], float, QualityFlags]:
    analyzer = AnalyzerId(value["analyzer"])
    quantity = QuantityId(value["quantity"])
    channel = ChannelId(value["channel"])
    order = (
        None
        if value.get("harmonic_order") in (None, "")
        else _decode_int(value["harmonic_order"])
    )
    frequency_raw = value.get("frequency_hz")
    frequency = None if frequency_raw in (None, "") else _decode_float(frequency_raw)
    number = _decode_float(value["value"])
    flags = _flags(value.get("flags", value.get("record_flags", 0)))
    return (analyzer, quantity, channel, order, frequency), number, flags


def _parse_event(value: dict[str, Any]) -> AnalysisEvent:
    end = value.get("end_sample_index")
    return AnalysisEvent(
        kind=EventKind(value["kind"]),
        affected_channels=tuple(ChannelId(item) for item in value["affected_channels"]),
        extreme_value=_decode_float(value["extreme_value"]),
        reference_value=_decode_float(value["reference_value"]),
        start_sample_index=_decode_int(value["start_sample_index"]),
        end_sample_index=None if end in (None, "") else _decode_int(end),
        status=EventStatus(value["status"]),
        flags=_flags(value.get("flags", value.get("event_flags", 0))),
    )


def _capture_sample_count(samples_json: str) -> int:
    count = 0
    for raw_sample in _array_items(samples_json):
        _decode_float(json.loads(raw_sample))
        count += 1
    return count


def _parse_capture_json(raw: str) -> CaptureSummary:
    values: dict[str, Any] = {}
    sample_count: int | None = None
    for key, raw_value in _object_items(raw):
        if key == "samples":
            sample_count = _capture_sample_count(raw_value)
        else:
            values[key] = json.loads(raw_value)
    if sample_count is None:
        raise ValueError("capture has no samples array")
    return CaptureSummary(
        analyzer=AnalyzerId(values["analyzer"]),
        kind=EventKind(values["kind"]),
        channel=ChannelId(values["channel"]),
        start_sample_index=_decode_int(values["start_sample_index"]),
        trigger_sample_index=_decode_int(values["trigger_sample_index"]),
        sample_rate=_decode_float(values["sample_rate"]),
        sample_count=sample_count,
    )


def _parse_capture_csv(row: dict[str, Any]) -> CaptureSummary:
    sample_count = _capture_sample_count(row.get("capture_samples") or "")
    return CaptureSummary(
        analyzer=AnalyzerId(row["capture_analyzer"]),
        kind=EventKind(row["capture_kind"]),
        channel=ChannelId(row["capture_channel"]),
        start_sample_index=_decode_int(row["capture_start_sample_index"]),
        trigger_sample_index=_decode_int(row["trigger_sample_index"]),
        sample_rate=_decode_float(row["capture_sample_rate"]),
        sample_count=sample_count,
    )


def _append_issue(diagnostics: list[str], path: Path, message: str) -> None:
    diagnostics.append(f"{path.name}: {message}")


class SessionHistoryReader(HistoryReaderPort):
    """Discover session logs and incrementally aggregate their measurement rows."""

    def __init__(self, log_directory: str | Path = "logs") -> None:
        self.log_directory = Path(log_directory)

    def list_sessions(self) -> tuple[SessionSummary, ...]:
        if not self.log_directory.exists() or not self.log_directory.is_dir():
            return ()
        try:
            paths = sorted(
                path
                for path in self.log_directory.iterdir()
                if path.is_file() and path.suffix.lower() in (".jsonl", ".csv")
            )
        except OSError:
            return ()
        summaries: list[SessionSummary] = []
        for path in paths:
            metadata, diagnostics = _metadata_from_file(path)
            summaries.append(
                _summary_from_metadata(path, metadata, diagnostics)
                if metadata is not None
                else _fallback_summary(path, diagnostics)
            )
        summaries.sort(
            key=lambda item: (_timestamp_sort_value(item), item.session_path),
            reverse=True,
        )
        return tuple(summaries)

    def load_session(self, session_path: str) -> HistoricalSession:
        path = Path(session_path)
        metadata, diagnostics = _metadata_from_file(path)
        summary = (
            _summary_from_metadata(path, metadata, diagnostics)
            if metadata is not None
            else _fallback_summary(path, diagnostics)
        )
        accumulators: dict[tuple[Any, ...], _Accumulator] = {}
        events: list[AnalysisEvent] = []
        captures: list[CaptureSummary] = []
        record_count = 0
        dropped_records = 0

        if not path.is_file():
            _append_issue(diagnostics, path, "session file is unavailable")
        elif path.suffix.lower() == ".jsonl":
            record_count, dropped_records = self._load_jsonl(
                path, accumulators, events, captures, diagnostics
            )
        elif path.suffix.lower() == ".csv":
            record_count, dropped_records = self._load_csv(
                path, accumulators, events, captures, diagnostics
            )
        else:
            _append_issue(diagnostics, path, "unsupported log format")

        statistics = tuple(
            QuantityStatistics(
                analyzer=key[0],
                quantity=key[1],
                channel=key[2],
                harmonic_order=key[3],
                frequency_hz=key[4],
                count=accumulator.count,
                minimum=accumulator.minimum,
                maximum=accumulator.maximum,
                mean=accumulator.total / accumulator.count,
                total=accumulator.total,
                flags=accumulator.flags,
            )
            for key, accumulator in sorted(
                accumulators.items(),
                key=lambda entry: tuple(
                    "" if part is None else str(part.value if hasattr(part, "value") else part)
                    for part in entry[0]
                ),
            )
        )
        return HistoricalSession(
            summary=summary,
            statistics=statistics,
            events=tuple(events),
            captures=tuple(captures),
            record_count=record_count,
            event_count=len(events),
            capture_count=len(captures),
            dropped_records=dropped_records,
            diagnostics=tuple(diagnostics),
        )

    def _load_jsonl(
        self,
        path: Path,
        accumulators: dict[tuple[Any, ...], _Accumulator],
        events: list[AnalysisEvent],
        captures: list[CaptureSummary],
        diagnostics: list[str],
    ) -> tuple[int, int]:
        record_count = 0
        dropped_records = 0
        try:
            with path.open("r", encoding="utf-8") as stream:
                for line_number, line in enumerate(stream, start=1):
                    if not line.strip():
                        continue
                    try:
                        top = dict(_object_items(line))
                        entry_type = json.loads(top.get("type", '""'))
                        if entry_type == "session_metadata":
                            continue
                        if entry_type != "batch":
                            raise ValueError(f"unknown JSONL entry type {entry_type!r}")
                        if "dropped_records" in top:
                            dropped_records += _decode_int(json.loads(top["dropped_records"]))
                        if "records" in top:
                            for raw_record in _array_items(top["records"]):
                                try:
                                    key, number, flags = _parse_record(json.loads(raw_record))
                                    accumulators.setdefault(key, _Accumulator()).add(number, flags)
                                    record_count += 1
                                except (KeyError, TypeError, ValueError, OverflowError) as exc:
                                    _append_issue(
                                        diagnostics,
                                        path,
                                        f"line {line_number}: skipped malformed record ({exc})",
                                    )
                        if "events" in top:
                            for raw_event in _array_items(top["events"]):
                                try:
                                    events.append(_parse_event(json.loads(raw_event)))
                                except (KeyError, TypeError, ValueError, OverflowError) as exc:
                                    _append_issue(
                                        diagnostics,
                                        path,
                                        f"line {line_number}: skipped malformed event ({exc})",
                                    )
                        if "captures" in top:
                            for raw_capture in _array_items(top["captures"]):
                                try:
                                    captures.append(_parse_capture_json(raw_capture))
                                except (KeyError, TypeError, ValueError, OverflowError) as exc:
                                    _append_issue(
                                        diagnostics,
                                        path,
                                        f"line {line_number}: skipped malformed capture ({exc})",
                                    )
                    except (ValueError, json.JSONDecodeError, TypeError, KeyError) as exc:
                        _append_issue(
                            diagnostics,
                            path,
                            f"line {line_number}: malformed JSONL entry ({exc})",
                        )
                        if not line.endswith(("\n", "\r")):
                            diagnostics.append("incomplete or still recording")
        except (OSError, UnicodeError) as exc:
            _append_issue(diagnostics, path, f"unable to read session: {exc}")
        return record_count, dropped_records

    def _load_csv(
        self,
        path: Path,
        accumulators: dict[tuple[Any, ...], _Accumulator],
        events: list[AnalysisEvent],
        captures: list[CaptureSummary],
        diagnostics: list[str],
    ) -> tuple[int, int]:
        record_count = 0
        dropped_records = 0
        try:
            with path.open("r", encoding="utf-8", newline="") as stream:
                rows = csv.DictReader(stream)
                try:
                    for row_number, row in enumerate(rows, start=2):
                        if None in row:
                            _append_issue(
                                diagnostics,
                                path,
                                f"row {row_number}: malformed CSV row with extra fields",
                            )
                            continue
                        row_type = row.get("row_type")
                        try:
                            if row_type == "batch":
                                dropped_records += _decode_int(row.get("dropped_records") or 0)
                            elif row_type == "record":
                                key, number, flags = _parse_record(row)
                                accumulators.setdefault(key, _Accumulator()).add(number, flags)
                                record_count += 1
                            elif row_type == "event":
                                values = dict(row)
                                values["affected_channels"] = json.loads(
                                    row.get("affected_channels") or "[]"
                                )
                                events.append(_parse_event(values))
                            elif row_type == "capture":
                                captures.append(_parse_capture_csv(row))
                            elif row_type != "session_metadata":
                                raise ValueError(f"unknown CSV row_type {row_type!r}")
                        except (
                            KeyError,
                            TypeError,
                            ValueError,
                            OverflowError,
                            json.JSONDecodeError,
                        ) as exc:
                            _append_issue(
                                diagnostics,
                                path,
                                f"row {row_number}: skipped malformed {row_type or 'unknown'} row ({exc})",
                            )
                            if any(value is None for value in row.values()):
                                diagnostics.append("incomplete or still recording")
                except csv.Error as exc:
                    _append_issue(diagnostics, path, f"malformed CSV stream: {exc}")
                    diagnostics.append("incomplete or still recording")
        except (OSError, UnicodeError) as exc:
            _append_issue(diagnostics, path, f"unable to read session: {exc}")
        return record_count, dropped_records