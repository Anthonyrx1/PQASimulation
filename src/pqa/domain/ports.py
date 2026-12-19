from typing import Protocol

from pqa.domain.signal import SampleBlock


class SignalSource(Protocol):
    def next_block(self) -> SampleBlock | None:
        ...

    def reset(self) -> None:
        ...


class EnginePort(Protocol):
    def process(self, block: SampleBlock) -> None:
        ...


class SinkPort(Protocol):
    def write(self, block: SampleBlock) -> None:
        ...