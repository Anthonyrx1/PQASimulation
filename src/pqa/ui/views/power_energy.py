"""Three-phase active, apparent, and distortion power."""

from __future__ import annotations

from tkinter import ttk

from pqa.domain.results import AnalysisBatch, AnalyzerId, QuantityId
from pqa.ui.view import TableView, format_value


class PowerEnergyView(TableView):
    view_id = "power_energy"
    title = "Power / Energy"
    accepted_analyzers = frozenset((AnalyzerId.POWER_ENERGY,))
    quantities = frozenset((
        QuantityId.ACTIVE_POWER,
        QuantityId.APPARENT_POWER,
        QuantityId.DISTORTION_POWER,
    ))

    def __init__(self, parent: ttk.Misc) -> None:
        super().__init__(
            parent,
            (
                ("quantity", "Measurement", 280),
                ("value", "Value", 180),
                ("channel", "Aggregate channel", 180),
            ),
        )
        self._values: dict[QuantityId, float] = {}

    def render(self, batch: AnalysisBatch) -> None:
        for record in batch.records:
            if (
                record.analyzer is AnalyzerId.POWER_ENERGY
                and record.quantity in self.quantities
            ):
                self._values[record.quantity] = record.value
        labels = {
            QuantityId.ACTIVE_POWER: "Active power",
            QuantityId.APPARENT_POWER: "Apparent power",
            QuantityId.DISTORTION_POWER: "Distortion power",
        }
        rows = [
            (labels[quantity], format_value(value), "L1 (3-phase aggregate)")
            for quantity, value in sorted(self._values.items(), key=lambda item: item[0].value)
        ]
        self.replace_rows(rows)