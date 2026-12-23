"""Voltage dip, swell, and interruption event table."""

from __future__ import annotations

from tkinter import StringVar, ttk

from pqa.domain.results import AnalysisBatch, AnalyzerId, QualityFlags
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
        self._event_filter = StringVar(value="All Events")
        self._status_filter = StringVar(value="All Statuses")
        ttk.Label(self.toolbar, text="Event").pack(side="left", padx=(0, 6))
        ttk.Combobox(
            self.toolbar,
            textvariable=self._event_filter,
            values=("All Events", "DIP", "SWELL", "INTERRUPTION"),
            state="readonly",
            width=16,
        ).pack(side="left", padx=(0, 12))
        ttk.Label(self.toolbar, text="Status").pack(side="left", padx=(0, 6))
        ttk.Combobox(
            self.toolbar,
            textvariable=self._status_filter,
            values=("All Statuses", "OPEN", "CLOSED", "INCOMPLETE"),
            state="readonly",
            width=16,
        ).pack(side="left")
        self._event_filter.trace_add("write", lambda *_args: self._rerender())
        self._status_filter.trace_add("write", lambda *_args: self._rerender())
        self._events: list[object] = []

    def render(self, batch: AnalysisBatch) -> None:
        for event in batch.events:
            self._events.append(event)
        self._events = self._events[-250:]
        self._rerender()

    def _rerender(self) -> None:
        rows = []
        for event in self._events:
            if self._event_filter.get() != "All Events" and event.kind.value != self._event_filter.get():
                continue
            if self._status_filter.get() != "All Statuses":
                status_filter = self._status_filter.get()
                if status_filter == "INCOMPLETE":
                    if event.status.value != "INCOMPLETE" and not (event.flags & QualityFlags.INCOMPLETE):
                        continue
                elif event.status.value != status_filter:
                    continue
            status = event.status.value
            if event.flags & QualityFlags.INCOMPLETE:
                status += " / INCOMPLETE flag"
            rows.append(
                (
                    event.kind.value,
                    ", ".join(channel.value for channel in event.affected_channels),
                    format_value(event.extreme_value),
                    format_value(event.reference_value),
                    event.start_sample_index,
                    event.end_sample_index if event.end_sample_index is not None else "-",
                    status,
                )
            )
        self.replace_rows(rows)