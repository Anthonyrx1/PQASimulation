"""Harmonic magnitudes, THD, and native spectrum chart."""

from __future__ import annotations

from tkinter import StringVar, ttk

from pqa.domain.results import AnalysisBatch, AnalyzerId, QuantityId
from pqa.ui.charts import HarmonicBarChart
from pqa.ui.view import TableView, format_value


class HarmonicsView(TableView):
    view_id = "harmonics"
    title = "Harmonics"
    accepted_analyzers = frozenset((AnalyzerId.HARMONICS,))
    quantities = frozenset((QuantityId.HARMONIC_MAGNITUDE, QuantityId.THD))

    def __init__(self, parent: ttk.Misc, h_max: int = 50) -> None:
        super().__init__(
            parent,
            (
                ("channel", "Phase", 130),
                ("order", "Order", 120),
                ("magnitude", "Magnitude / THD", 200),
            ),
        )
        self._phase_filter = StringVar(value="All Phases")
        self._order_filter = StringVar(value="All Orders")
        self._display_filter = StringVar(value="Table & Spectrum")
        ttk.Label(self.toolbar, text="Phase").pack(side="left", padx=(0, 6))
        ttk.Combobox(
            self.toolbar,
            textvariable=self._phase_filter,
            values=("All Phases", "L1", "L2", "L3"),
            state="readonly",
            width=14,
        ).pack(side="left", padx=(0, 10))
        ttk.Label(self.toolbar, text="Order").pack(side="left", padx=(0, 6))
        ttk.Combobox(
            self.toolbar,
            textvariable=self._order_filter,
            values=("All Orders", "Odd Harmonics", "Even Harmonics", "THD Only"),
            state="readonly",
            width=16,
        ).pack(side="left", padx=(0, 10))
        ttk.Label(self.toolbar, text="Display").pack(side="left", padx=(0, 6))
        ttk.Combobox(
            self.toolbar,
            textvariable=self._display_filter,
            values=("Table & Spectrum", "Table Only", "Spectrum Only"),
            state="readonly",
            width=18,
        ).pack(side="left")
        self._values: dict[tuple[str, int | None], float] = {}
        self.chart = HarmonicBarChart(self, h_max=h_max)
        self.chart.pack_forget()
        self._phase_filter.trace_add("write", lambda *_args: self._rerender())
        self._order_filter.trace_add("write", lambda *_args: self._rerender())
        self._display_filter.trace_add("write", lambda *_args: self._rerender())

    def render(self, batch: AnalysisBatch) -> None:
        for record in batch.records:
            if record.analyzer is AnalyzerId.HARMONICS and record.quantity in self.quantities:
                self._values[(record.channel.value, record.harmonic_order)] = record.value
        self._rerender()

    def _rerender(self) -> None:
        phase = self._phase_filter.get()
        order_filter = self._order_filter.get()
        display = self._display_filter.get()
        rows = []
        chart_values: dict[int, float] = {}

        for (channel, order), value in sorted(
            self._values.items(),
            key=lambda item: (
                item[0][0],
                item[0][1] is None,
                item[0][1] if item[0][1] is not None else 0,
            ),
        ):
            if phase != "All Phases" and channel != phase:
                continue
            if order_filter == "Odd Harmonics" and (order is None or order % 2 == 0):
                continue
            if order_filter == "Even Harmonics" and (order is None or order % 2 != 0):
                continue
            if order_filter == "THD Only" and order is not None:
                continue
            rows.append(
                (
                    channel,
                    "THD" if order is None else order,
                    format_value(value),
                )
            )
            if order is not None:
                chart_values[order] = value

        if display in ("Table & Spectrum", "Table Only"):
            self.table.pack(side="left", fill="both", expand=True)
        else:
            self.table.pack_forget()
        if display in ("Table & Spectrum", "Spectrum Only"):
            self.chart.pack(side="left", fill="both", expand=True)
            self.chart.update_values(chart_values)
        else:
            self.chart.pack_forget()
        self.replace_rows(rows)
