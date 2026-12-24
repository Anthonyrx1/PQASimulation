"""Deterministic exports for already-parsed historical sessions."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import TextIO

from pqa.domain.results import (
    HistoricalSession,
    QuantityId,
    QuantityStatistics,
)


_CSV_REPORT_FIELDS = (
    "row_type",
    "analyzer",
    "quantity",
    "channel",
    "channel_label",
    "harmonic_order",
    "frequency_hz",
    "count",
    "minimum",
    "maximum",
    "mean",
    "total",
    "reported_value_kind",
    "reported_value",
    "flags",
    "kind",
    "affected_channels",
    "extreme_value",
    "reference_value",
    "start_sample_index",
    "end_sample_index",
    "status",
    "start_time_seconds",
    "end_time_seconds",
    "duration_seconds",
    "dropped_records",
)

_ENERGY_QUANTITIES = frozenset(
    {
        QuantityId.ACTIVE_ENERGY,
        QuantityId.IMPORT_ENERGY,
        QuantityId.EXPORT_ENERGY,
        QuantityId.REACTIVE_ENERGY,
    }
)


def _channel_label(statistic: QuantityStatistics) -> str:
    if (
        statistic.channel.value == "L1"
        and statistic.analyzer.value in {"UNBALANCE", "POWER_ENERGY"}
    ):
        return "Three-phase/system aggregate (stored under L1)"
    return statistic.channel.value


def _report_value(statistic: QuantityStatistics) -> tuple[str, float]:
    if statistic.quantity in _ENERGY_QUANTITIES:
        return "total", statistic.total
    return "mean", statistic.mean


def _statistics_key(statistic: QuantityStatistics) -> tuple[str, str, str, int, float]:
    return (
        statistic.analyzer.value,
        statistic.quantity.value,
        statistic.channel.value,
        -1 if statistic.harmonic_order is None else statistic.harmonic_order,
        -1.0 if statistic.frequency_hz is None else statistic.frequency_hz,
    )


def _event_times(event: object, sample_rate: float | None) -> tuple[float | str, ...]:
    if sample_rate is None or sample_rate <= 0:
        return ()
    start = event.start_sample_index / sample_rate
    if event.end_sample_index is None:
        return (start, "", "")
    end = event.end_sample_index / sample_rate
    return (start, end, (event.end_sample_index - event.start_sample_index) / sample_rate)


def _format_metadata(session: HistoricalSession) -> tuple[tuple[str, object], ...]:
    summary = session.summary
    return (
        ("Session ID", summary.session_id),
        ("Session start time", summary.session_start_time or ""),
        ("Input mode", summary.input_mode),
        ("Input file", summary.input_file_path or ""),
        ("Random seed", "" if summary.random_seed is None else summary.random_seed),
        ("Sample rate (Hz)", "" if summary.sample_rate is None else summary.sample_rate),
        ("Session path", summary.session_path),
        ("Record count", session.record_count),
        ("Event count", session.event_count),
        ("Capture count", session.capture_count),
        ("Dropped records", session.dropped_records),
    )


def _markdown_cell(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


class SessionReportBuilder:
    """Write Markdown or CSV summaries without accessing source log files."""

    def export(self, session: HistoricalSession, destination: str | Path) -> Path:
        path = Path(destination)
        extension = path.suffix.lower()
        if extension == ".md":
            self.write_markdown(session, path)
        elif extension == ".csv":
            self.write_csv(session, path)
        else:
            raise ValueError("report destination must have a .md or .csv extension")
        return path

    def write_markdown(
        self,
        session: HistoricalSession,
        destination: str | Path | TextIO,
    ) -> None:
        output, should_close = self._open_text_destination(destination)
        try:
            self._write_markdown(session, output)
        finally:
            if should_close:
                output.close()

    def write_csv(
        self,
        session: HistoricalSession,
        destination: str | Path | TextIO,
    ) -> None:
        output, should_close = self._open_text_destination(destination, newline="")
        try:
            writer = csv.DictWriter(
                output,
                fieldnames=_CSV_REPORT_FIELDS,
                extrasaction="raise",
                lineterminator="\n",
            )
            writer.writeheader()
            writer.writerow(
                {
                    "row_type": "session",
                    "analyzer": "",
                    "quantity": "",
                    "channel": "",
                    "channel_label": "",
                    "harmonic_order": "",
                    "frequency_hz": "",
                    "count": session.record_count,
                    "minimum": "",
                    "maximum": "",
                    "mean": "",
                    "total": "",
                    "reported_value_kind": "",
                    "reported_value": "",
                    "flags": "",
                    "kind": "",
                    "affected_channels": "",
                    "extreme_value": "",
                    "reference_value": "",
                    "start_sample_index": "",
                    "end_sample_index": "",
                    "status": "",
                    "start_time_seconds": "",
                    "end_time_seconds": "",
                    "duration_seconds": "",
                    "dropped_records": session.dropped_records,
                }
            )
            for statistic in sorted(session.statistics, key=_statistics_key):
                value_kind, reported_value = _report_value(statistic)
                writer.writerow(
                    {
                        "row_type": "statistic",
                        "analyzer": statistic.analyzer.value,
                        "quantity": statistic.quantity.value,
                        "channel": statistic.channel.value,
                        "channel_label": _channel_label(statistic),
                        "harmonic_order": (
                            "" if statistic.harmonic_order is None else statistic.harmonic_order
                        ),
                        "frequency_hz": (
                            "" if statistic.frequency_hz is None else statistic.frequency_hz
                        ),
                        "count": statistic.count,
                        "minimum": statistic.minimum,
                        "maximum": statistic.maximum,
                        "mean": statistic.mean,
                        "total": statistic.total,
                        "reported_value_kind": value_kind,
                        "reported_value": reported_value,
                        "flags": int(statistic.flags),
                    }
                )
            for event in session.events:
                times = _event_times(event, session.summary.sample_rate)
                writer.writerow(
                    {
                        "row_type": "event",
                        "kind": event.kind.value,
                        "affected_channels": ";".join(
                            channel.value for channel in event.affected_channels
                        ),
                        "extreme_value": event.extreme_value,
                        "reference_value": event.reference_value,
                        "start_sample_index": event.start_sample_index,
                        "end_sample_index": (
                            "" if event.end_sample_index is None else event.end_sample_index
                        ),
                        "status": event.status.value,
                        "start_time_seconds": times[0] if times else "",
                        "end_time_seconds": times[1] if times else "",
                        "duration_seconds": times[2] if times else "",
                        "flags": int(event.flags),
                    }
                )
        finally:
            if should_close:
                output.close()

    @staticmethod
    def _open_text_destination(
        destination: str | Path | TextIO,
        newline: str | None = None,
    ) -> tuple[TextIO, bool]:
        if hasattr(destination, "write"):
            return destination, False  # type: ignore[return-value]
        return Path(destination).open("w", encoding="utf-8", newline=newline), True

    def _write_markdown(self, session: HistoricalSession, output: TextIO) -> None:
        output.write("# PQA Session Report\n\n")
        output.write(
            "This report summarizes simulation model outputs and does not constitute "
            "formal IEC/IEEE compliance certification.\n\n"
        )
        output.write("## Session metadata\n\n")
        output.write("| Field | Value |\n| --- | --- |\n")
        for label, value in _format_metadata(session):
            output.write(f"| {_markdown_cell(label)} | {_markdown_cell(value)} |\n")
        if session.dropped_records:
            output.write(
                f"\n**Warning: {session.dropped_records} dropped records were reported "
                "by the session.**\n"
            )

        output.write("\n## Grouped measurement statistics\n\n")
        if session.statistics:
            output.write(
                "| Analyzer | Quantity | Channel | Harmonic | Frequency (Hz) | Count | "
                "Minimum | Maximum | Mean | Total | Reported value |\n"
                "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |\n"
            )
            for statistic in sorted(session.statistics, key=_statistics_key):
                value_kind, reported_value = _report_value(statistic)
                order = "" if statistic.harmonic_order is None else statistic.harmonic_order
                frequency = "" if statistic.frequency_hz is None else statistic.frequency_hz
                output.write(
                    "| "
                    + " | ".join(
                        _markdown_cell(value)
                        for value in (
                            statistic.analyzer.value,
                            statistic.quantity.value,
                            _channel_label(statistic),
                            order,
                            frequency,
                            statistic.count,
                            statistic.minimum,
                            statistic.maximum,
                            statistic.mean,
                            statistic.total,
                            f"{value_kind}: {reported_value}",
                        )
                    )
                    + " |\n"
                )
        else:
            output.write("No valid measurement records were found.\n")

        output.write("\n## Capture summaries\n\n")
        if session.captures:
            output.write(
                "| Analyzer | Kind | Channel | Start sample | Trigger sample | "
                "Sample rate (Hz) | Sample count |\n"
                "| --- | --- | --- | ---: | ---: | ---: | ---: |\n"
            )
            for capture in session.captures:
                output.write(
                    "| "
                    + " | ".join(
                        _markdown_cell(value)
                        for value in (
                            capture.analyzer.value,
                            capture.kind.value,
                            capture.channel.value,
                            capture.start_sample_index,
                            capture.trigger_sample_index,
                            capture.sample_rate,
                            capture.sample_count,
                        )
                    )
                    + " |\n"
                )
        else:
            output.write("No captures were recorded.\n")

        output.write("\n## Event log\n\n")
        if session.events:
            has_rate = session.summary.sample_rate is not None
            headers = [
                "Kind",
                "Affected channels",
                "Extreme",
                "Reference",
                "Start sample",
                "End sample",
                "Status",
                "Flags",
            ]
            if has_rate:
                headers.extend(("Start (s)", "End (s)", "Duration (s)"))
            output.write("| " + " | ".join(headers) + " |\n")
            output.write("| " + " | ".join("---" for _ in headers) + " |\n")
            for event in session.events:
                values: list[object] = [
                    event.kind.value,
                    ", ".join(channel.value for channel in event.affected_channels),
                    event.extreme_value,
                    event.reference_value,
                    event.start_sample_index,
                    "" if event.end_sample_index is None else event.end_sample_index,
                    event.status.value,
                    int(event.flags),
                ]
                if has_rate:
                    times = _event_times(event, session.summary.sample_rate)
                    values.extend(times)
                output.write(
                    "| "
                    + " | ".join(_markdown_cell(value) for value in values)
                    + " |\n"
                )
        else:
            output.write("No events were recorded.\n")

        output.write("\n## Diagnostics\n\n")
        diagnostics = list(session.diagnostics)
        if session.dropped_records:
            diagnostics.append(f"Warning: dropped_records={session.dropped_records}")
        if diagnostics:
            for diagnostic in diagnostics:
                output.write(f"- {_markdown_cell(diagnostic)}\n")
        else:
            output.write("No diagnostics.\n")