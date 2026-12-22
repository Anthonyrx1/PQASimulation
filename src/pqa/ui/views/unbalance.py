"""Three-phase negative- and zero-sequence ratios."""

from __future__ import annotations

from tkinter import ttk

from pqa.domain.results import AnalysisBatch, AnalyzerId, QuantityId
from pqa.ui.view import TableView, format_value


class UnbalanceView(TableView):
    view_id = "unbalance"
    title = "Unbalance"
    accepted_analyzers = frozenset((AnalyzerId.UNBALANCE,))
    quantities = frozenset((
        QuantityId.NEGATIVE_SEQUENCE_RATIO,
        QuantityId.ZERO_SEQUENCE_RATIO,
    ))

    def __init__(self, parent: ttk.Misc) -> None:
        super().__init__(
            parent,
            (
                ("quantity", "Sequence component", 280),
                ("value", "Ratio", 180),
                ("channel", "Aggregate channel", 180),
            ),
        )
        self._values: dict[QuantityId, float] = {}

    def render(self, batch: AnalysisBatch) -> None:
        for record in batch.records:
            if (
                record.analyzer is AnalyzerId.UNBALANCE
                and record.quantity in self.quantities
            ):
                self._values[record.quantity] = record.value
        labels = {
            QuantityId.NEGATIVE_SEQUENCE_RATIO: "Negative sequence ratio",
            QuantityId.ZERO_SEQUENCE_RATIO: "Zero sequence ratio",
        }
        rows = [
            (labels[quantity], format_value(value), "L1 (3-phase aggregate)")
            for quantity, value in sorted(self._values.items(), key=lambda item: item[0].value)
        ]
        self.replace_rows(rows)