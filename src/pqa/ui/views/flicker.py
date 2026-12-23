"""Flicker severity Pst/Plt presentation."""

from __future__ import annotations

from tkinter import StringVar, ttk

from pqa.domain.results import AnalysisBatch, AnalyzerId, QualityFlags, QuantityId
from pqa.ui.view import TableView, format_value


class FlickerView(TableView):
    view_id = "flicker"
    title = "Flicker"
    accepted_analyzers = frozenset((AnalyzerId.FLICKER,))
    quantities = frozenset((QuantityId.FLICKER_PST, QuantityId.FLICKER_PLT))

    def __init__(self, parent: ttk.Misc) -> None:
        super().__init__(
            parent,
            (
                ("quantity", "Measurement", 180),
                ("channel", "Phase", 130),
                ("value", "Value", 150),
                ("samples", "Window samples", 150),
                ("status", "Status", 180),
            ),
        )
        self._phase_filter = StringVar(value="All Phases")
        ttk.Label(self.toolbar, text="Phase").pack(side="left", padx=(0, 8))
        combobox = ttk.Combobox(
            self.toolbar,
            textvariable=self._phase_filter,
            values=("All Phases", "L1", "L2", "L3"),
            state="readonly",
            width=16,
        )
        combobox.pack(side="left")
        self._phase_filter.trace_add("write", lambda *_args: self._rerender())
        self._values: dict[tuple[QuantityId, str], tuple[float, int, QualityFlags]] = {}

    def render(self, batch: AnalysisBatch) -> None:
        for record in batch.records:
            if record.analyzer is AnalyzerId.FLICKER and record.quantity in self.quantities:
                self._values[
                    (record.quantity, record.channel.value)
                ] = (record.value, record.sample_count, record.flags)
        self._rerender()

    def _rerender(self) -> None:
        phase = self._phase_filter.get()
        labels = {
            QuantityId.FLICKER_PST: "Pst",
            QuantityId.FLICKER_PLT: "Plt",
        }
        rows = []
        for (quantity, channel), (value, samples, flags) in sorted(
            self._values.items(),
            key=lambda item: (item[0][1], item[0][0].value),
        ):
            if phase != "All Phases" and channel != phase:
                continue
            status = (
                "Incomplete / Diagnostic"
                if flags & QualityFlags.INCOMPLETE
                else "Complete"
            )
            rows.append((labels[quantity], channel, format_value(value), samples, status))
        self.replace_rows(rows)