"""Voltage dip, swell, and interruption event table."""

from __future__ import annotations

from tkinter import ttk

from pqa.domain.results import AnalysisBatch, AnalyzerId
from pqa.ui.view import TableView, format_value


class DipsSwellsView(TableView):
    view_id = "dips_swells"
    title = "Dips / Swells / Interruptions"
    accepted_analyzers = frozenset((AnalyzerId.VOLTAGE_EVENTS,))
    quantities = frozenset()

    def __init__(self, parent: ttk.Misc) -> None:
        super().__init__(
            parent,
            (
                ("kind", "Event", 150),
                ("channels", "Affected phases", 180),
                ("extreme", "Extreme", 110),
                ("reference", "Reference", 110),
                ("start", "Start sample", 130),
                ("end", "End sample", 130),
                ("status", "Status", 130),
            ),
        )
        self._events: list[tuple[object, ...]] = []

    def render(self, batch: AnalysisBatch) -> None:
        for event in batch.events:
            self._events.append(
                (
                    event.kind.value,
                    ", ".join(channel.value for channel in event.affected_channels),
                    format_value(event.extreme_value),
                    format_value(event.reference_value),
                    event.start_sample_index,
                    event.end_sample_index if event.end_sample_index is not None else "-",
                    event.status.value,
                )
            )
        self._events = self._events[-250:]
        self.replace_rows(self._events)