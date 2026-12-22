"""Harmonic magnitudes and total harmonic distortion."""

from __future__ import annotations

from tkinter import ttk

from pqa.domain.results import AnalysisBatch, AnalyzerId, QuantityId
from pqa.ui.view import TableView, format_value


class HarmonicsView(TableView):
    view_id = "harmonics"
    title = "Harmonics"
    accepted_analyzers = frozenset((AnalyzerId.HARMONICS,))
    quantities = frozenset((QuantityId.HARMONIC_MAGNITUDE, QuantityId.THD))

    def __init__(self, parent: ttk.Misc) -> None:
        super().__init__(
            parent,
            (
                ("channel", "Phase", 130),
                ("order", "Order", 120),
                ("magnitude", "Magnitude / THD", 200),
            ),
        )
        self._values: dict[tuple[str, int | None], float] = {}

    def render(self, batch: AnalysisBatch) -> None:
        for record in batch.records:
            if (
                record.analyzer is AnalyzerId.HARMONICS
                and record.quantity in self.quantities
            ):
                self._values[(record.channel.value, record.harmonic_order)] = record.value
        rows = [
            (
                channel,
                "THD" if order is None else order,
                format_value(value),
            )
            for (channel, order), value in sorted(
                self._values.items(),
                key=lambda item: (
                    item[0][0],
                    item[0][1] is None,
                    item[0][1] if item[0][1] is not None else 0,
                ),
            )
        ]
        self.replace_rows(rows)