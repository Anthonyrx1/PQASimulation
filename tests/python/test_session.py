import threading

import numpy as np
import pytest

from pqa.app.session import Session, SessionState
from pqa.domain.results import (
    AnalysisBatch,
    AnalysisRecord,
    AnalyzerId,
    ChannelId,
    QualityFlags,
    QuantityId,
)
from pqa.domain.signal import SampleBlock


def sample_block(index: int) -> SampleBlock:
    channel = np.array([float(index)], dtype=np.float64)
    return SampleBlock(
        voltage_l1=channel,
        voltage_l2=channel,
        voltage_l3=channel,
        current_l1=channel,
        current_l2=channel,
        current_l3=channel,
        sample_rate=1000.0,
        first_sample_index=index,
        session_start_time=0.0,
    )


def batch(value: float = 1.0) -> AnalysisBatch:
    return AnalysisBatch(
        records=(
            AnalysisRecord(
                analyzer=AnalyzerId.RMS,
                quantity=QuantityId.VOLTAGE_RMS,
                channel=ChannelId.L1,
                harmonic_order=None,
                value=value,
                global_start_sample_index=0,
                sample_count=1,
                flags=QualityFlags.NONE,
            ),
        ),
        events=(),
        dropped_records=0,
        flags=QualityFlags.NONE,
    )


class FiniteSource:
    session_metadata = {"random_seed": 1234}

    def __init__(self, count):
        self.count = count
        self.index = 0

    def reset(self):
        self.index = 0

    def next_block(self):
        if self.index >= self.count:
            return None
        block = sample_block(self.index)
        self.index += 1
        return block


class RecordingEngine:
    def __init__(self, *, fail_process=False):
        self.calls = []
        self.thread_ids = set()
        self.fail_process = fail_process

    def _record(self, call):
        self.calls.append(call)
        self.thread_ids.add(threading.get_ident())

    def reset(self):
        self._record("reset")

    def process(self, block):
        self._record("process")
        if self.fail_process:
            raise ValueError("simulated processing failure")
        return batch(float(block.first_sample_index))

    def flush(self):
        self._record("flush")
        return AnalysisBatch((), (), 0, QualityFlags.NONE)


class RecordingSink:
    def __init__(self):
        self.batches = []
        self.closed = False
        self.metadata = {}

    def add_metadata(self, values):
        self.metadata.update(values)

    def write(self, batch_value):
        self.batches.append(batch_value)

    def close(self):
        self.closed = True


def test_session_serializes_engine_logs_all_batches_and_drops_old_ui_updates():
    source = FiniteSource(20)
    engine = RecordingEngine()
    sink = RecordingSink()
    session = Session(source, engine, sink)

    session.start()
    assert session.join(timeout=5)

    assert session.state is SessionState.COMPLETED
    assert engine.calls == ["reset"] + ["process"] * 20 + ["flush"]
    assert len(engine.thread_ids) == 1
    assert len(sink.batches) == 21
    assert sink.closed
    assert sink.metadata["random_seed"] == 1234
    assert session.ui_updates.maxsize == 16
    assert session.ui_updates.qsize() == 16
    assert session.dropped_ui_updates == 4
    assert session.ui_updates.get_nowait().records[0].value == 4.0
    assert session.ui_updates.get_nowait().records[0].value == 5.0


def test_session_manual_stop_flushes_before_exit():
    entered_source = threading.Event()
    release_source = threading.Event()

    class BlockingSource(FiniteSource):
        def __init__(self):
            super().__init__(10)

        def next_block(self):
            if self.index == 1:
                entered_source.set()
                release_source.wait(timeout=5)
            return super().next_block()

    engine = RecordingEngine()
    sink = RecordingSink()
    session = Session(BlockingSource(), engine, sink)
    session.start()
    assert entered_source.wait(timeout=5)
    session.stop()
    release_source.set()
    assert session.join(timeout=5)

    assert session.state is SessionState.STOPPED
    assert engine.calls[-1] == "flush"
    assert len(sink.batches) == 3
    assert sink.closed


def test_session_failure_still_flushes_and_closes_sink():
    engine = RecordingEngine(fail_process=True)
    sink = RecordingSink()
    session = Session(FiniteSource(1), engine, sink)
    session.start()

    with pytest.raises(RuntimeError, match="session processing failed"):
        session.join(timeout=5)

    assert session.state is SessionState.FAILED
    assert isinstance(session.error, ValueError)
    assert engine.calls == ["reset", "process", "flush"]
    assert len(sink.batches) == 1
    assert sink.closed