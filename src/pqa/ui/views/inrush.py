"""Inrush event and current-capture view."""

from pqa.domain.results import AnalysisBatch, AnalyzerId, EventKind, QualityFlags
from pqa.ui.charts import WaveformCaptureChart
from pqa.ui.view import TableView, format_value


class InrushView(TableView):
    view_id = "inrush"
    title = "Inrush"
    accepted_analyzers = frozenset((AnalyzerId.INRUSH,))

    def __init__(self, parent) -> None:
        super().__init__(
            parent,
            (
                ("channels", "Phase", 130),
                ("start", "Start sample", 130),
                ("end", "End sample", 130),
                ("extreme", "Peak RMS", 160),
                ("status", "Status", 180),
            ),
        )
        self.chart = WaveformCaptureChart(self)
        self.chart.pack(side="left", fill="both", expand=True)
        self.events = []
        self.captures = []

    def render(self, batch: AnalysisBatch) -> None:
        self.events.extend(
            event for event in batch.events if event.kind is EventKind.INRUSH
        )
        self.captures.extend(
            capture
            for capture in batch.captures
            if capture.analyzer is AnalyzerId.INRUSH
        )
        rows = [
            (
                ", ".join(channel.value for channel in event.affected_channels),
                event.start_sample_index,
                event.end_sample_index if event.end_sample_index is not None else "-",
                format_value(event.extreme_value),
                "Incomplete" if event.flags & QualityFlags.INCOMPLETE else event.status.value,
            )
            for event in self.events[-250:]
        ]
        self.replace_rows(rows)
        if self.captures:
            self.chart.update_samples(self.captures[-1].samples)
