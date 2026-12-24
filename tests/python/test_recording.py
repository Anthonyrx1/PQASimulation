import csv
import json

import pytest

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
from pqa.recording.history import SessionHistoryReader
from pqa.recording.report import SessionReportBuilder
from pqa.recording.session_log import SessionLog


def sample_batch():
    record = AnalysisRecord(
        analyzer=AnalyzerId.HARMONICS,
        quantity=QuantityId.HARMONIC_MAGNITUDE,
        channel=ChannelId.L2,
        harmonic_order=5,
        value=12.5,
        global_start_sample_index=1024,
        sample_count=512,
        flags=QualityFlags.LOW_SIGNAL,
    )
    event = AnalysisEvent(
        kind=EventKind.DIP,
        affected_channels=(ChannelId.L1, ChannelId.L3),
        extreme_value=90.0,
        reference_value=120.0,
        start_sample_index=1500,
        end_sample_index=None,
        status=EventStatus.INCOMPLETE,
        flags=QualityFlags.INCOMPLETE,
    )
    return AnalysisBatch(
        records=(record,),
        events=(event,),
        dropped_records=2,
        flags=QualityFlags.DROPPED_RECORDS,
    )


def test_jsonl_session_log_preserves_metadata_records_and_events(tmp_path):
    path = tmp_path / "session.jsonl"
    log = SessionLog(path, {"input_mode": "file", "input_file_path": "wave.csv"})
    log.add_metadata({"random_seed": 31415})
    log.write(sample_batch())
    log.close()

    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert rows[0]["type"] == "session_metadata"
    assert rows[0]["metadata"]["random_seed"] == 31415
    assert rows[1]["type"] == "batch"
    assert rows[1]["dropped_records"] == 2
    assert rows[1]["records"][0]["harmonic_order"] == 5
    assert rows[1]["records"][0]["flags"] == int(QualityFlags.LOW_SIGNAL)
    assert rows[1]["events"][0]["status"] == "INCOMPLETE"
    assert rows[1]["events"][0]["affected_channels"] == ["L1", "L3"]
    with pytest.raises(RuntimeError, match="closed"):
        log.write(sample_batch())


def test_csv_session_log_writes_batch_record_and_event_rows(tmp_path):
    path = tmp_path / "session.csv"
    with SessionLog(path, {"input_mode": "randomized_scenario"}) as log:
        log.write(sample_batch())

    with path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert [row["row_type"] for row in rows] == [
        "session_metadata",
        "batch",
        "record",
        "event",
    ]
    metadata = json.loads(rows[0]["metadata"])
    assert metadata["input_mode"] == "randomized_scenario"
    assert rows[1]["dropped_records"] == "2"
    assert rows[2]["quantity"] == "HARMONIC_MAGNITUDE"
    assert rows[2]["harmonic_order"] == "5"
    assert rows[3]["status"] == "INCOMPLETE"
    assert json.loads(rows[3]["affected_channels"]) == ["L1", "L3"]


def test_session_log_rejects_bad_formats_and_writes_after_close(tmp_path):
    with pytest.raises(ValueError, match="format"):
        SessionLog(tmp_path / "session.txt")
    log = SessionLog(tmp_path / "closed.jsonl")
    log.close()
    with pytest.raises(RuntimeError, match="closed"):
        log.flush()


def test_session_log_closes_stream_even_when_flush_fails(tmp_path):
    class FlushFailure:
        closed = False

        def flush(self):
            raise OSError("flush failed")

        def close(self):
            self.closed = True

    log = SessionLog(tmp_path / "failure.jsonl")
    log._stream.close()
    stream = FlushFailure()
    log._stream = stream

    with pytest.raises(OSError, match="flush failed"):
        log.close()

    assert stream.closed
    with pytest.raises(RuntimeError, match="closed"):
        log.flush()


@pytest.mark.parametrize("suffix", ("jsonl", "csv"))
def test_history_and_report_round_trip_log_contracts(tmp_path, suffix):
    log_path = tmp_path / f"session.{suffix}"
    metadata = {
        "session_id": "history-case",
        "session_start_time": 1000.0,
        "input_mode": "random",
        "random_seed": 71,
        "sample_rate": 1000.0,
    }
    records = (
        AnalysisRecord(
            AnalyzerId.MAINS_SIGNALING,
            QuantityId.MAINS_SIGNALING_VOLTAGE,
            ChannelId.L1,
            None,
            10.0,
            100,
            20,
            QualityFlags.LOW_SIGNAL,
            frequency_hz=300.0,
        ),
        AnalysisRecord(
            AnalyzerId.MAINS_SIGNALING,
            QuantityId.MAINS_SIGNALING_VOLTAGE,
            ChannelId.L1,
            None,
            14.0,
            120,
            20,
            QualityFlags.NONE,
            frequency_hz=300.0,
        ),
        AnalysisRecord(
            AnalyzerId.MAINS_SIGNALING,
            QuantityId.MAINS_SIGNALING_VOLTAGE,
            ChannelId.L1,
            None,
            30.0,
            140,
            20,
            QualityFlags.NONE,
            frequency_hz=600.0,
        ),
        AnalysisRecord(
            AnalyzerId.POWER_ENERGY,
            QuantityId.ACTIVE_ENERGY,
            ChannelId.L1,
            None,
            2.0,
            160,
            20,
            QualityFlags.NONE,
        ),
        AnalysisRecord(
            AnalyzerId.POWER_ENERGY,
            QuantityId.ACTIVE_ENERGY,
            ChannelId.L1,
            None,
            3.0,
            180,
            20,
            QualityFlags.NONE,
        ),
    )
    event = AnalysisEvent(
        EventKind.DIP,
        (ChannelId.L1, ChannelId.L3),
        90.0,
        120.0,
        200,
        300,
        EventStatus.CLOSED,
        QualityFlags.NONE,
    )
    capture = AnalysisCapture(
        AnalyzerId.TRANSIENTS,
        EventKind.TRANSIENT,
        ChannelId.L2,
        250,
        260,
        1000.0,
        (0.25, -0.5, 0.75),
    )
    with SessionLog(log_path, metadata) as log:
        log.write(AnalysisBatch(records, (event,), 2, QualityFlags.DROPPED_RECORDS, (capture,)))

    reader = SessionHistoryReader(tmp_path)
    listed = reader.list_sessions()
    assert len(listed) == 1
    assert listed[0].session_id == "history-case"
    history = reader.load_session(str(log_path))
    assert history.summary.random_seed == 71
    assert history.summary.sample_rate == 1000.0
    assert history.record_count == 5
    assert history.event_count == 1
    assert history.capture_count == 1
    assert history.dropped_records == 2
    assert history.events[0] == event
    assert history.captures[0].sample_count == 3
    assert not hasattr(history.captures[0], "samples")

    carrier_stats = [
        item
        for item in history.statistics
        if item.quantity is QuantityId.MAINS_SIGNALING_VOLTAGE
    ]
    assert len(carrier_stats) == 2
    grouped = next(item for item in carrier_stats if item.frequency_hz == 300.0)
    assert (grouped.count, grouped.minimum, grouped.maximum, grouped.mean, grouped.total) == (
        2,
        10.0,
        14.0,
        12.0,
        24.0,
    )
    energy = next(item for item in history.statistics if item.quantity is QuantityId.ACTIVE_ENERGY)
    assert (energy.mean, energy.total) == (2.5, 5.0)

    builder = SessionReportBuilder()
    markdown_path = tmp_path / "report.md"
    csv_path = tmp_path / "report.csv"
    builder.export(history, markdown_path)
    builder.export(history, csv_path)
    markdown = markdown_path.read_text(encoding="utf-8")
    assert "does not constitute formal IEC/IEEE compliance certification" in markdown
    assert "Three-phase/system aggregate" in markdown
    assert "300.0" in markdown
    assert "Duration (s)" in markdown
    assert "Warning: 2 dropped records" in markdown
    with csv_path.open(encoding="utf-8", newline="") as stream:
        report_rows = list(csv.DictReader(stream))
    assert {row["row_type"] for row in report_rows} == {"session", "statistic", "event"}
    csv_energy = next(
        row
        for row in report_rows
        if row["row_type"] == "statistic" and row["quantity"] == "ACTIVE_ENERGY"
    )
    assert csv_energy["reported_value_kind"] == "total"
    assert float(csv_energy["reported_value"]) == 5.0
    csv_event = next(row for row in report_rows if row["row_type"] == "event")
    assert float(csv_event["start_time_seconds"]) == 0.2
    assert float(csv_event["duration_seconds"]) == 0.1


def test_history_skips_bad_entries_and_marks_truncated_jsonl(tmp_path):
    path = tmp_path / "truncated.jsonl"
    metadata = {
        "session_id": "truncated",
        "session_start_time": 1.0,
        "input_mode": "file",
    }
    valid_batch = {
        "type": "batch",
        "dropped_records": 0,
        "records": [
            {
                "analyzer": "RMS",
                "quantity": "VOLTAGE_RMS",
                "channel": "L1",
                "harmonic_order": None,
                "value": 120.0,
                "global_start_sample_index": 0,
                "sample_count": 10,
                "flags": 0,
                "frequency_hz": None,
            },
            {
                "analyzer": "NOT_AN_ANALYZER",
                "quantity": "VOLTAGE_RMS",
                "channel": "L1",
                "value": 1.0,
            },
        ],
        "events": [],
        "captures": [],
    }
    path.write_text(
        json.dumps({"type": "session_metadata", "metadata": metadata})
        + "\n"
        + json.dumps(valid_batch)
        + "\n"
        + '{"type":"batch","records":',
        encoding="utf-8",
    )

    history = SessionHistoryReader(tmp_path).load_session(str(path))
    assert history.record_count == 1
    assert history.statistics[0].mean == 120.0
    assert any("unknown enum" in issue or "NOT_AN_ANALYZER" in issue for issue in history.diagnostics)
    assert "incomplete or still recording" in history.diagnostics


def test_history_handles_empty_logs_legacy_metadata_and_large_csv_capture(tmp_path):
    empty_path = tmp_path / "empty.jsonl"
    empty_path.write_text("", encoding="utf-8")
    assert SessionHistoryReader(tmp_path).list_sessions()[0].diagnostics

    legacy_path = tmp_path / "legacy.jsonl"
    legacy_metadata = {
        "session_id": "legacy",
        "session_start_time": 2.0,
        "input_mode": "random",
    }
    event = {
        "kind": "SWELL",
        "affected_channels": ["L1"],
        "extreme_value": 130.0,
        "reference_value": 120.0,
        "start_sample_index": 100,
        "end_sample_index": 200,
        "status": "CLOSED",
        "flags": 0,
    }
    legacy_path.write_text(
        json.dumps({"type": "session_metadata", "metadata": legacy_metadata})
        + "\n"
        + json.dumps(
            {
                "type": "batch",
                "dropped_records": 0,
                "records": [],
                "events": [event],
                "captures": [],
            }
        )
        + "\n",
        encoding="utf-8",
    )
    legacy_history = SessionHistoryReader(tmp_path).load_session(str(legacy_path))
    assert legacy_history.summary.sample_rate is None

    large_path = tmp_path / "large-capture.csv"
    capture = AnalysisCapture(
        AnalyzerId.TRANSIENTS,
        EventKind.TRANSIENT,
        ChannelId.L1,
        0,
        5,
        50000.0,
        tuple(float(index % 10) for index in range(50000)),
    )
    with SessionLog(large_path, {"sample_rate": 50000.0}) as log:
        log.write(AnalysisBatch((), (), 0, QualityFlags.NONE, (capture,)))
    large_history = SessionHistoryReader(tmp_path).load_session(str(large_path))
    assert large_history.captures[0].sample_count == 50000