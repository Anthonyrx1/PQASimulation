"""Mains signaling voltage measurements."""

from pqa.domain.results import AnalysisBatch, AnalyzerId, QuantityId
from pqa.ui.view import TableView, format_value


class MainsSignalingView(TableView):
    view_id = "mains_signaling"
    title = "Mains Signaling"
    accepted_analyzers = frozenset((AnalyzerId.MAINS_SIGNALING,))

    def __init__(self, parent) -> None:
        super().__init__(
            parent,
            (
                ("channel", "Phase", 130),
                ("frequency", "Carrier Hz", 180),
                ("value", "RMS voltage", 180),
            ),
        )
        self.values = {}

    def render(self, batch: AnalysisBatch) -> None:
        for record in batch.records:
            if (
                record.analyzer is AnalyzerId.MAINS_SIGNALING
                and record.quantity is QuantityId.MAINS_SIGNALING_VOLTAGE
            ):
                self.values[(record.channel.value, record.frequency_hz)] = record.value
        rows = [
            (
                channel,
                format_value(frequency) if frequency is not None else "-",
                format_value(value),
            )
            for (channel, frequency), value in sorted(
                self.values.items(),
                key=lambda item: (item[0][0], item[0][1] or 0.0),
            )
        ]
        self.replace_rows(rows)
