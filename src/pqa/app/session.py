"""Serialized worker-thread orchestration for a source/engine/sink session."""

from __future__ import annotations

import queue
import threading
from enum import Enum
from typing import Any

from pqa.domain.ports import EnginePort, SignalSource, SinkPort
from pqa.domain.results import AnalysisBatch


class SessionState(str, Enum):
    NEW = "new"
    RUNNING = "running"
    COMPLETED = "completed"
    STOPPED = "stopped"
    FAILED = "failed"


class Session:
    """Run one complete pipeline on a dedicated engine-owning worker thread.

    UI updates use a 16-entry drop-oldest queue. Batch writes to the sink
    always happen before publication, and queue pressure never delays logging.
    """

    def __init__(
        self,
        source: SignalSource,
        engine: EnginePort,
        sink: SinkPort,
    ) -> None:
        self.source = source
        self.engine = engine
        self.sink = sink
        self.ui_updates: queue.Queue[AnalysisBatch] = queue.Queue(maxsize=16)
        self.capture_updates: queue.Queue[AnalysisBatch] = queue.Queue(maxsize=64)
        self.dropped_capture_updates = 0
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._state = SessionState.NEW
        self._state_lock = threading.Lock()
        self._error: BaseException | None = None
        self._dropped_ui_updates = 0

        metadata = getattr(source, "session_metadata", None)
        add_metadata = getattr(sink, "add_metadata", None)
        if metadata is not None and callable(add_metadata):
            add_metadata(metadata)

    @property
    def state(self) -> SessionState:
        with self._state_lock:
            return self._state

    @property
    def error(self) -> BaseException | None:
        return self._error

    @property
    def dropped_ui_updates(self) -> int:
        return self._dropped_ui_updates

    @property
    def is_alive(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        with self._state_lock:
            if self._state is not SessionState.NEW:
                raise RuntimeError("a session can only be started once")
            self._state = SessionState.RUNNING
            self._thread = threading.Thread(
                target=self._run,
                name="pqa-session-worker",
                daemon=False,
            )
            self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()

    def join(self, timeout: float | None = None) -> bool:
        thread = self._thread
        if thread is None:
            raise RuntimeError("session has not been started")
        thread.join(timeout)
        if thread.is_alive():
            return False
        if self._error is not None:
            raise RuntimeError("session processing failed") from self._error
        return True

    def _run(self) -> None:
        naturally_completed = False
        failure: BaseException | None = None
        try:
            self.source.reset()
            self.engine.reset()
            while not self._stop_event.is_set():
                block = self.source.next_block()
                if block is None:
                    naturally_completed = not self._stop_event.is_set()
                    break
                batch = self.engine.process(block)
                self.sink.write(batch)
                self._publish(batch)
        except BaseException as exc:
            failure = exc
        finally:
            try:
                final_batch = self.engine.flush()
                self.sink.write(final_batch)
                self._publish(final_batch)
            except BaseException as exc:
                if failure is None:
                    failure = exc
                elif hasattr(failure, "add_note"):
                    failure.add_note(f"Finalization also failed: {exc!r}")

            close = getattr(self.sink, "close", None)
            if callable(close):
                try:
                    close()
                except BaseException as exc:
                    if failure is None:
                        failure = exc
                    elif hasattr(failure, "add_note"):
                        failure.add_note(f"Sink close also failed: {exc!r}")

            self._error = failure
            with self._state_lock:
                if failure is not None:
                    self._state = SessionState.FAILED
                elif naturally_completed:
                    self._state = SessionState.COMPLETED
                else:
                    self._state = SessionState.STOPPED

    def _publish(self, batch: AnalysisBatch) -> None:
        if not (
            batch.records
            or batch.events
            or batch.captures
            or batch.dropped_records
            or batch.flags
        ):
            return
        if batch.events or batch.captures:
            self._publish_capture_queue(batch)
        if not (batch.records or batch.dropped_records or batch.flags):
            return
        while True:
            try:
                self.ui_updates.put_nowait(batch)
                return
            except queue.Full:
                try:
                    self.ui_updates.get_nowait()
                except queue.Empty:
                    continue
                else:
                    self.ui_updates.task_done()
                    self._dropped_ui_updates += 1

    def _publish_capture_queue(self, batch: AnalysisBatch) -> None:
        while True:
            try:
                self.capture_updates.put_nowait(batch)
                return
            except queue.Full:
                try:
                    self.capture_updates.get_nowait()
                except queue.Empty:
                    continue
                else:
                    self.capture_updates.task_done()
                    self.dropped_capture_updates += 1