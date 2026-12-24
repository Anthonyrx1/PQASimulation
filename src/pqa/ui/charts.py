"""Native Tk canvas charts for PQA measurement views."""

from __future__ import annotations

from collections.abc import Mapping
from tkinter import Canvas, ttk


class HarmonicBarChart(ttk.Frame):
    """Responsive vertical bar chart for actual harmonic-record magnitudes."""

    def __init__(
        self,
        parent: ttk.Misc,
        h_max: int = 50,
    ) -> None:
        super().__init__(parent)
        self.h_max = max(1, int(h_max))
        self._values: Mapping[int, float] = {}
        self.canvas = Canvas(
            self,
            highlightthickness=0,
            background="#ffffff",
            height=260,
        )
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _event: self.redraw())

    def update_values(self, values: Mapping[int, float]) -> None:
        self._values = dict(values)
        self.redraw()

    def redraw(self) -> None:
        canvas = self.canvas
        canvas.delete("all")
        width = max(canvas.winfo_width(), 320)
        height = max(canvas.winfo_height(), 260)
        left, right, top, bottom = 58, 18, 28, 52
        plot_width = max(1, width - left - right)
        plot_height = max(1, height - top - bottom)

        canvas.create_line(left, top, left, height - bottom, fill="#7a8791")
        canvas.create_line(left, height - bottom, width - right, height - bottom, fill="#7a8791")
        for tick in range(6):
            y = height - bottom - (tick * plot_height / 5)
            canvas.create_line(left, y, width - right, y, fill="#dce3e8")

        if not self._values:
            canvas.create_text(
                width / 2,
                height / 2,
                text="No harmonic measurements received",
                fill="#60717d",
            )
            canvas.create_text(width / 2, height - 12, text="Harmonic order")
            canvas.create_text(12, height / 2, text="Magnitude", angle=90)
            return

        present_orders = sorted(
            order for order in self._values
            if 1 <= order <= self.h_max
        )
        count = max(len(present_orders), 1)
        slot = plot_width / count
        bar_width = max(2.0, slot * 0.68)
        maximum = max(
            max(abs(value) for value in self._values.values()),
            1e-12,
        )

        for tick in range(6):
            value = maximum * tick / 5
            y = height - bottom - (tick * plot_height / 5)
            canvas.create_text(
                left - 8,
                y,
                text=f"{value:.3g}",
                anchor="e",
                fill="#60717d",
                font=("Segoe UI", 8),
            )

        for index, order in enumerate(present_orders):
            value = self._values[order]
            bar_height = abs(value) / maximum * plot_height
            x_center = left + slot * (index + 0.5)
            x1 = x_center - bar_width / 2
            x2 = x_center + bar_width / 2
            y2 = height - bottom
            y1 = y2 - bar_height
            canvas.create_rectangle(
                x1,
                y1,
                x2,
                y2,
                fill="#3f78a5",
                outline="#2f617f",
            )
            canvas.create_text(
                x_center,
                y2 + 12,
                text=str(order),
                fill="#60717d",
                font=("Segoe UI", 8),
            )

        canvas.create_text(
            width / 2,
            height - 12,
            text="Harmonic order",
            fill="#263640",
        )
        canvas.create_text(
            12,
            height / 2,
            text="Magnitude",
            angle=90,
            fill="#263640",
        )


class WaveformCaptureChart(ttk.Frame):
    """Downsample captured waveforms by min/max per canvas pixel column."""

    def __init__(self, parent: ttk.Misc) -> None:
        super().__init__(parent)
        self.samples: tuple[float, ...] = ()
        self.canvas = Canvas(
            self,
            highlightthickness=0,
            background="#ffffff",
            height=220,
        )
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _event: self.redraw())

    def update_samples(self, samples: tuple[float, ...]) -> None:
        self.samples = tuple(samples)
        self.redraw()

    def redraw(self) -> None:
        canvas = self.canvas
        canvas.delete("all")
        width = max(canvas.winfo_width(), 320)
        height = max(canvas.winfo_height(), 220)
        left, right, top, bottom = 48, 18, 20, 32
        plot_width = max(1, width - left - right)
        plot_height = max(1, height - top - bottom)
        canvas.create_line(left, top, left, height - bottom, fill="#7a8791")
        canvas.create_line(left, height - bottom, width - right, height - bottom, fill="#7a8791")
        if not self.samples:
            canvas.create_text(width / 2, height / 2, text="No capture received")
            return
        minimum = min(self.samples)
        maximum = max(self.samples)
        span = max(maximum - minimum, 1.0e-12)
        columns = int(plot_width)
        size = len(self.samples)
        previous_min_y: int | None = None
        previous_max_y: int | None = None
        for column in range(columns):
            start = column * size // columns
            stop = max(start + 1, (column + 1) * size // columns)
            stop = min(stop, size)
            segment = self.samples[start:stop]
            if not segment:
                continue
            segment_min = min(segment)
            segment_max = max(segment)
            min_y = int(height - bottom - (segment_min - minimum) / span * plot_height)
            max_y = int(height - bottom - (segment_max - minimum) / span * plot_height)
            x = left + column
            if previous_min_y is not None:
                canvas.create_line(
                    left + column - 1,
                    previous_min_y,
                    x,
                    min_y,
                    fill="#2f617f",
                )
                canvas.create_line(
                    left + column - 1,
                    previous_max_y,
                    x,
                    max_y,
                    fill="#3f78a5",
                )
            previous_min_y = min_y
            previous_max_y = max_y
        canvas.create_text(width / 2, height - 12, text="Capture samples")