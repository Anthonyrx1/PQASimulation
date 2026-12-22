import csv
import json

import pytest

from pqa.domain.results import (
    AnalysisBatch,
    AnalysisEvent,
    AnalysisRecord,
    AnalyzerId,
    ChannelId,
    EventKind,
    EventStatus,
    QualityFlags,
    QuantityId,
)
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