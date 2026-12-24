from typing import Protocol

from pqa.domain.signal import SampleBlock
from pqa.domain.results import AnalysisBatch, HistoricalSession, SessionSummary


class SignalSource(Protocol):
    def next_block(self) -> SampleBlock | None:
        ...

    def reset(self) -> None:
        ...


class EnginePort(Protocol):
    def process(self, block: SampleBlock) -> AnalysisBatch:
        ...

    def flush(self) -> AnalysisBatch:
        ...

    def reset(self) -> None:
        ...


class SinkPort(Protocol):
    def write(self, batch: AnalysisBatch) -> None:
        ...


class HistoryReaderPort(Protocol):
    def list_sessions(self) -> tuple[SessionSummary, ...]:
        ...

    def load_session(self, session_path: str) -> HistoricalSession:
        ...