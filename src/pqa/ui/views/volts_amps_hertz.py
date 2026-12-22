"""Three-phase voltage, current, and frequency summary."""

from __future__ import annotations

from tkinter import ttk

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
        rows = [
            (
                labels[quantity][0],
                channel.value,
                format_value(value),
                labels[quantity][1],
            )
            for (quantity, channel), value in sorted(
                self._values.items(),
                key=lambda item: (
                    item[0][0].value,
                    item[0][1].value,
                ),
            )
        ]
        self.replace_rows(rows)