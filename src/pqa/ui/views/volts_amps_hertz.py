"""Three-phase voltage, current, and frequency summary."""

from __future__ import annotations

from tkinter import StringVar, ttk

from pqa.domain.results import AnalysisBatch, AnalyzerId, ChannelId, QuantityId
from pqa.ui.view import TableView, format_value


class VoltsAmpsHertzView(TableView):
    view_id = "volts_amps_hertz"
    title = "Volts / Amps / Hertz"
    accepted_analyzers = frozenset((AnalyzerId.RMS, AnalyzerId.FREQUENCY))
    quantities = frozenset((
        QuantityId.VOLTAGE_RMS,
        QuantityId.CURRENT_RMS,
        QuantityId.FUNDAMENTAL_FREQUENCY,
    ))

    def __init__(self, parent: ttk.Misc) -> None:
        super().__init__(
            parent,
            (
                ("quantity", "Measurement", 260),
                ("channel", "Phase", 140),
                ("value", "Value", 180),
                ("unit", "Unit", 100),
            ),
        )
        self._values: dict[tuple[QuantityId, ChannelId], float] = {}
        self._phase_filter = StringVar(value="All Phases")
        ttk.Label(self.toolbar, text="Phase").pack(side="left", padx=(0, 8))
        ttk.Combobox(
            self.toolbar,
            textvariable=self._phase_filter,
            values=("All Phases", "L1", "L2", "L3"),
            state="readonly",
            width=16,
        ).pack(side="left")
        self._phase_filter.trace_add("write", lambda *_args: self._rerender())

    def render(self, batch: AnalysisBatch) -> None:
        for record in batch.records:
            if (
                record.analyzer in self.accepted_analyzers
                and record.quantity in self.quantities
            ):
                self._values[(record.quantity, record.channel)] = record.value
        labels = {
            QuantityId.VOLTAGE_RMS: ("Voltage RMS", "V"),
            QuantityId.CURRENT_RMS: ("Current RMS", "A"),
            QuantityId.FUNDAMENTAL_FREQUENCY: ("Fundamental frequency", "Hz"),
        }
        self._rerender()

    def _rerender(self) -> None:
        phase = self._phase_filter.get()
        labels = {
            QuantityId.VOLTAGE_RMS: ("Voltage RMS", "V"),
            QuantityId.CURRENT_RMS: ("Current RMS", "A"),
            QuantityId.FUNDAMENTAL_FREQUENCY: ("Fundamental frequency", "Hz"),
        }
        rows = []
        for (quantity, channel), value in sorted(
            self._values.items(),
            key=lambda item: (item[0][0].value, item[0][1].value),
        ):
            if quantity is QuantityId.FUNDAMENTAL_FREQUENCY:
                if phase != "All Phases" and channel.value != phase:
                    continue
            elif phase != "All Phases" and channel.value != phase:
                continue
            rows.append(
                (
                    labels[quantity][0],
                    channel.value,
                    format_value(value),
                    labels[quantity][1],
                )
            )
        self.replace_rows(rows)