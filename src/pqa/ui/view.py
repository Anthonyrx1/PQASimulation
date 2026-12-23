"""Reusable contracts and widgets for modular measurement views."""

from __future__ import annotations

from typing import Protocol

from tkinter import ttk

from pqa.domain.results import AnalysisBatch, AnalyzerId, QuantityId


class MeasurementView(Protocol):
    view_id: str
    title: str
    accepted_analyzers: frozenset[AnalyzerId]
    quantities: frozenset[QuantityId]

    def render(self, batch: AnalysisBatch) -> None:
        """Update the view from one immutable analysis batch."""


class TableView(ttk.Frame):
    """Base table widget shared by the implemented measurement views."""

    view_id = ""
    title = ""
    accepted_analyzers: frozenset[AnalyzerId] = frozenset()
    quantities: frozenset[QuantityId] = frozenset()

    def __init__(
        self,
        parent: ttk.Misc,
        columns: tuple[tuple[str, str, int], ...],
    ) -> None:
        super().__init__(parent, padding=16)
        ttk.Label(self, text=self.title, style="PqaTitle.TLabel").pack(
            anchor="w", pady=(0, 12)
        )
        self.toolbar = ttk.Frame(self)
        self.toolbar.pack(fill="x", pady=(0, 10))
        self.table = ttk.Treeview(
            self,
            columns=tuple(column[0] for column in columns),
            show="headings",
            height=16,
        )
        for key, label, width in columns:
            self.table.heading(key, text=label)
            self.table.column(key, width=width, anchor="center", stretch=True)
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scrollbar.set)
        self.table.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

    def replace_rows(self, rows: list[tuple[object, ...]]) -> None:
        children = self.table.get_children()
        if children:
            self.table.delete(*children)
        for row in rows:
            self.table.insert("", "end", values=row)


def format_value(value: float) -> str:
    return f"{value:.6g}"