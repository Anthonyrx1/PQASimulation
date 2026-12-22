"""Validated finite waveform sources.

CSV files use columns ``t,V_L1,V_L2,V_L3,I_L1,I_L2,I_L3`` with optional
``I_N``. Time is seconds, voltages are volts, and currents are amperes.

JSON files use ``sample_rate``, ``units`` (``time: s``, ``voltage: V``,
``current: A``), and a ``channels`` object with those same channel keys.
An optional ``time`` array is checked for strict ordering and uniform sample
spacing; optional ``session_start_time`` is wall-clock epoch seconds.
"""

from __future__ import annotations

import csv
import json
import math
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from pqa.domain.settings import PQASettings
from pqa.domain.signal import SampleBlock


_REQUIRED_CHANNELS = ("V_L1", "V_L2", "V_L3", "I_L1", "I_L2", "I_L3")
_OPTIONAL_CHANNELS = ("I_N",)
_ALL_CHANNELS = _REQUIRED_CHANNELS + _OPTIONAL_CHANNELS


@dataclass(frozen=True, slots=True)
class ParsedWaveform:
    sample_rate: float
    channels: Mapping[str, np.ndarray]
    timestamps: np.ndarray | None = None
    session_start_time: float | None = None


WaveformParser = Callable[[Path], ParsedWaveform]


class ParserRegistry:
    """Maps file suffixes to independent waveform parsers."""

    def __init__(self) -> None:
        self._parsers: dict[str, WaveformParser] = {}

    def register(self, extensions: str | tuple[str, ...], parser: WaveformParser) -> None:
        if not callable(parser):
            raise TypeError("parser must be callable")
        requested = (extensions,) if isinstance(extensions, str) else tuple(extensions)
        if not requested:
            raise ValueError("at least one file extension is required")
        for extension in requested:
            normalized = extension.lower()
            if not normalized.startswith(".") or normalized == ".":
                raise ValueError("extensions must begin with a dot")
            self._parsers[normalized] = parser

    def parse(self, path: Path) -> ParsedWaveform:
        parser = self._parsers.get(path.suffix.lower())
        if parser is None:
            supported = ", ".join(sorted(self._parsers))
            raise ValueError(
                f"Unsupported waveform file extension {path.suffix!r}; "
                f"registered extensions: {supported}"
            )
        return parser(path)


def _float_array(values: Any, label: str) -> np.ndarray:
    try:
        array = np.asarray(values, dtype=np.float64)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{label} must contain numeric values") from exc
    if array.ndim != 1:
        raise ValueError(f"{label} must be a one-dimensional array")
    if array.size == 0:
        raise ValueError(f"{label} must not be empty")
    if not np.all(np.isfinite(array)):
        raise ValueError(f"{label} contains NaN or infinity")
    return np.ascontiguousarray(array, dtype=np.float64)


def _parse_csv(path: Path) -> ParsedWaveform:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames is None:
            raise ValueError("CSV waveform file must contain a header")
        raw_headers = list(reader.fieldnames)
        headers = [header.strip() for header in raw_headers]
        normalized = [header.upper() for header in headers]
        if len(set(normalized)) != len(normalized):
            raise ValueError("CSV waveform file contains duplicate column names")
        required = {"T", *_REQUIRED_CHANNELS}
        present = set(normalized)
        if not required.issubset(present):
            missing = sorted(required - present)
            raise ValueError(f"CSV waveform file is missing required columns: {missing}")
        unknown = present - required - set(_OPTIONAL_CHANNELS)
        if unknown:
            raise ValueError(f"CSV waveform file has unsupported columns: {sorted(unknown)}")

        rows = list(reader)
    if not rows:
        raise ValueError("CSV waveform file contains no samples")

    columns = {name: [] for name in normalized}
    for row_number, row in enumerate(rows, start=2):
        for original, canonical in zip(raw_headers, normalized):
            value = row.get(original)
            if value is None or value.strip() == "":
                raise ValueError(f"CSV row {row_number} has an empty {original} value")
            columns[canonical].append(value)

    time_values = _float_array(columns["T"], "CSV t column")
    channels = {
        key: _float_array(columns[key], f"CSV {key} column")
        for key in _ALL_CHANNELS
        if key in columns
    }
    sample_rate = _rate_from_timestamps(time_values)
    return ParsedWaveform(
        sample_rate=sample_rate,
        channels=channels,
        timestamps=time_values,
        session_start_time=None,
    )


def _parse_json(path: Path) -> ParsedWaveform:
    with path.open("r", encoding="utf-8") as stream:
        try:
            payload = json.load(stream)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Malformed waveform JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError("JSON waveform root must be an object")

    units = payload.get("units")
    if not isinstance(units, dict):
        raise ValueError("JSON waveform requires a units object")
    if units != {"time": "s", "voltage": "V", "current": "A"}:
        raise ValueError("JSON units must be exactly time=s, voltage=V, current=A")
    raw_channels = payload.get("channels")
    if not isinstance(raw_channels, dict):
        raise ValueError("JSON waveform requires a channels object")
    present = set(raw_channels)
    missing = set(_REQUIRED_CHANNELS) - present
    unknown = present - set(_ALL_CHANNELS)
    if missing:
        raise ValueError(f"JSON waveform is missing channels: {sorted(missing)}")
    if unknown:
        raise ValueError(f"JSON waveform has unsupported channels: {sorted(unknown)}")

    try:
        sample_rate = float(payload["sample_rate"])
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise ValueError("JSON waveform sample_rate must be numeric") from exc
    if not math.isfinite(sample_rate) or sample_rate <= 0:
        raise ValueError("JSON waveform sample_rate must be positive and finite")

    channels = {
        key: _float_array(raw_channels[key], f"JSON channel {key}")
        for key in raw_channels
    }
    timestamps = None
    if "time" in payload:
        timestamps = _float_array(payload["time"], "JSON time array")
    session_start_time = payload.get("session_start_time")
    if session_start_time is not None:
        try:
            session_start_time = float(session_start_time)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("session_start_time must be numeric epoch seconds") from exc
        if not math.isfinite(session_start_time):
            raise ValueError("session_start_time must be finite")
    return ParsedWaveform(sample_rate, channels, timestamps, session_start_time)


def _parse_comtrade(path: Path) -> ParsedWaveform:
    if path.suffix.lower() == ".dat":
        cfg_path = path.with_suffix(".cfg")
        data_path = path
    else:
        cfg_path = path
        data_path = path.with_suffix(".dat")
    if not cfg_path.is_file() or not data_path.is_file():
        raise FileNotFoundError(
            f"COMTRADE input requires matching .cfg and .dat files: {cfg_path}, {data_path}"
        )
    try:
        import comtrade
    except ImportError as exc:
        raise ImportError(
            "COMTRADE input requires the optional 'comtrade' package; "
            "install it with `python -m pip install comtrade`."
        ) from exc

    record = comtrade.Comtrade()
    record.load(str(cfg_path), str(data_path))

    rates = getattr(record, "sample_rates", None)
    if not rates or len(rates) != 1:
        raise ValueError("COMTRADE files with multiple or missing sample-rate sections are unsupported")
    try:
        sample_rate = float(rates[0][0])
    except (TypeError, ValueError, IndexError, OverflowError) as exc:
        raise ValueError("COMTRADE sample-rate section is invalid") from exc

    ids = list(getattr(record, "analog_channel_ids", ()))
    analog = list(getattr(record, "analog", ()))
    channels_info = list(getattr(getattr(record, "cfg", None), "analog_channels", ()))
    if len(ids) != len(analog) or len(ids) != len(channels_info):
        raise ValueError("COMTRADE analog channel metadata and samples do not align")
    if len({str(channel_id).upper() for channel_id in ids}) != len(ids):
        raise ValueError("COMTRADE analog channel identifiers must be unique")

    by_id: dict[str, np.ndarray] = {}
    for channel_id, samples, info in zip(ids, analog, channels_info):
        key = str(channel_id).strip().upper()
        if key not in _ALL_CHANNELS:
            raise ValueError(
                f"Unsupported COMTRADE analog channel {channel_id!r}; "
                "use explicit V_L1/V_L2/V_L3 and I_L1/I_L2/I_L3/I_N identifiers"
            )
        unit = str(getattr(info, "uu", "")).strip().lower()
        conversion = {
            "v": ("V_", 1.0),
            "kv": ("V_", 1000.0),
            "mv": ("V_", 0.001),
            "a": ("I_", 1.0),
            "ka": ("I_", 1000.0),
            "ma": ("I_", 0.001),
        }.get(unit)
        if conversion is None or not key.startswith(conversion[0]):
            raise ValueError(
                f"Unsupported or mismatched COMTRADE unit {unit!r} for channel {key}"
            )
        by_id[key] = _float_array(samples, f"COMTRADE channel {key}") * conversion[1]

    times = getattr(record, "time", None)
    timestamps = _float_array(times, "COMTRADE time array") if times is not None else None
    start_timestamp = getattr(record, "start_timestamp", None)
    session_start_time = (
        float(start_timestamp.timestamp())
        if hasattr(start_timestamp, "timestamp")
        else None
    )
    return ParsedWaveform(sample_rate, by_id, timestamps, session_start_time)


DEFAULT_PARSER_REGISTRY = ParserRegistry()
DEFAULT_PARSER_REGISTRY.register(".csv", _parse_csv)
DEFAULT_PARSER_REGISTRY.register(".json", _parse_json)
DEFAULT_PARSER_REGISTRY.register((".cfg", ".dat"), _parse_comtrade)


class FileSource:
    """Load, validate, and yield finite blocks from a waveform file."""

    def __init__(
        self,
        path: str | Path,
        settings: PQASettings,
        *,
        parser_registry: ParserRegistry | None = None,
    ) -> None:
        if not isinstance(settings, PQASettings):
            raise TypeError("settings must be PQASettings")
        self.path = Path(path)
        if not self.path.is_file():
            raise FileNotFoundError(f"Waveform file not found: {self.path}")
        self.settings = settings
        self.sample_rate = float(settings.sampling.sample_rate)
        self._parsed = (parser_registry or DEFAULT_PARSER_REGISTRY).parse(self.path)
        self._validate(self._parsed)
        self._channels = self._parsed.channels
        self._session_start_time = (
            float(self._parsed.session_start_time)
            if self._parsed.session_start_time is not None
            else time.time()
        )
        self._sample_count = next(iter(self._channels.values())).size
        self._next_index = 0

    @property
    def sample_count(self) -> int:
        return self._sample_count

    @property
    def session_metadata(self) -> dict[str, Any]:
        return {
            "input_mode": "file",
            "input_file_path": str(self.path.resolve()),
            "sample_rate": self.sample_rate,
            "sample_count": self._sample_count,
        }

    def reset(self) -> None:
        self._next_index = 0

    def next_block(self) -> SampleBlock | None:
        if self._next_index >= self._sample_count:
            return None
        start = self._next_index
        stop = min(start + self.settings.sampling.block_size, self._sample_count)

        def segment(name: str) -> np.ndarray:
            return np.ascontiguousarray(self._channels[name][start:stop], dtype=np.float64)

        block = SampleBlock(
            voltage_l1=segment("V_L1"),
            voltage_l2=segment("V_L2"),
            voltage_l3=segment("V_L3"),
            current_l1=segment("I_L1"),
            current_l2=segment("I_L2"),
            current_l3=segment("I_L3"),
            neutral_current=segment("I_N") if "I_N" in self._channels else None,
            sample_rate=self.sample_rate,
            first_sample_index=start,
            session_start_time=self._session_start_time,
        )
        self._next_index = stop
        return block

    def _validate(self, parsed: ParsedWaveform) -> None:
        if not math.isfinite(parsed.sample_rate) or parsed.sample_rate <= 0:
            raise ValueError("Input sample rate must be positive and finite")
        configured_rate = self.settings.sampling.sample_rate
        if not math.isclose(parsed.sample_rate, configured_rate, rel_tol=1e-9, abs_tol=1e-9):
            raise ValueError(
                f"Input sample rate {parsed.sample_rate:g} Hz does not match "
                f"configured rate {configured_rate:g} Hz"
            )

        channels: dict[str, Any] = {}
        for name, value in parsed.channels.items():
            canonical = str(name).strip().upper()
            if canonical in channels:
                raise ValueError(f"Input contains duplicate channel mapping: {canonical}")
            channels[canonical] = value
        missing = set(_REQUIRED_CHANNELS) - set(channels)
        unknown = set(channels) - set(_ALL_CHANNELS)
        if missing:
            raise ValueError(f"Input is missing required channels: {sorted(missing)}")
        if unknown:
            raise ValueError(f"Input contains unsupported channels: {sorted(unknown)}")

        validated = {name: _float_array(channels[name], name) for name in channels}
        lengths = {array.size for array in validated.values()}
        if len(lengths) != 1:
            raise ValueError("All input channels must have equal sample counts")
        sample_count = lengths.pop()
        cycle_samples = math.ceil(
            configured_rate / self.settings.scenario.fundamental_frequency_hz
        )
        if sample_count < cycle_samples:
            raise ValueError(
                f"Input must contain at least one fundamental cycle ({cycle_samples} samples)"
            )

        if parsed.timestamps is not None:
            timestamps = _float_array(parsed.timestamps, "time array")
            if timestamps.size != sample_count:
                raise ValueError("Time array length must match sample channel lengths")
            measured_rate = _rate_from_timestamps(timestamps)
            if not math.isclose(measured_rate, configured_rate, rel_tol=1e-7, abs_tol=1e-7):
                raise ValueError(
                    f"Timestamp spacing implies {measured_rate:g} Hz, not configured "
                    f"{configured_rate:g} Hz"
                )

        h_max = self.settings.features.h_max
        frequency = self.settings.scenario.fundamental_frequency_hz
        if configured_rate <= 2.0 * h_max * frequency:
            raise ValueError(
                "Input sampling rate violates harmonic Nyquist requirement: "
                f"sample_rate must be > 2 * h_max * fundamental_frequency "
                f"({2.0 * h_max * frequency:g} Hz)"
            )
        self._parsed = ParsedWaveform(
            sample_rate=configured_rate,
            channels=validated,
            timestamps=parsed.timestamps,
            session_start_time=parsed.session_start_time,
        )


def _rate_from_timestamps(timestamps: np.ndarray) -> float:
    if timestamps.ndim != 1 or timestamps.size < 2:
        raise ValueError("At least two timestamps are required to validate sample spacing")
    intervals = np.diff(timestamps)
    if not np.all(np.isfinite(intervals)) or np.any(intervals <= 0):
        raise ValueError("Timestamps must be finite and strictly increasing")
    interval = float(intervals[0])
    if not np.allclose(intervals, interval, rtol=1e-7, atol=max(1e-12, interval * 1e-9)):
        raise ValueError("Nonuniform timestamps are unsupported; resampling is not implemented")
    return 1.0 / interval