from typing import Protocol

from pqa.domain.signal import SampleBlock
from pqa.domain.results import AnalysisBatch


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