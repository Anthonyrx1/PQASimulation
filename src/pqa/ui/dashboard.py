"""Main PQA dashboard and measurement-view navigation."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from tkinter import StringVar, ttk

from pqa.domain.results import AnalysisBatch
from pqa.ui.view import MeasurementView
from pqa.ui.views.dips_swells import DipsSwellsView
from pqa.ui.views.harmonics import HarmonicsView
from pqa.ui.views.power_energy import PowerEnergyView
from pqa.ui.views.unbalance import UnbalanceView
from pqa.ui.views.volts_amps_hertz import VoltsAmpsHertzView


class Dashboard(ttk.Frame):
    """PQA shell displaying session status, metadata, and measurement views."""

    _VIEW_TYPES = (
        ("volts_amps_hertz", "Volts / Amps / Hertz", VoltsAmpsHertzView),
        ("dips_swells", "Dips / Swells", DipsSwellsView),
        ("harmonics", "Harmonics", HarmonicsView),
        ("unbalance", "Unbalance", UnbalanceView),
        ("power_energy", "Power / Energy", PowerEnergyView),
    )
    _UNAVAILABLE = ("Flicker", "Transients", "Inrush", "Mains Signaling")

    def __init__(
        self,
        parent: ttk.Misc,
        metadata: Mapping[str, object],
        on_stop: Callable[[], None],
        on_new_session: Callable[[], None],
    ) -> None:
        super().__init__(parent)
        self._on_stop = on_stop
        self._on_new_session = on_new_session
        self._status = StringVar(value="RUNNING")
        self._metadata = StringVar(value=self._metadata_text(metadata))
        self.views: dict[str, MeasurementView] = {}

        header = ttk.Frame(self, padding=(18, 12), style="PqaHeader.TFrame")
        header.pack(fill="x")
        heading = ttk.Frame(header, style="PqaHeader.TFrame")
        heading.pack(side="left", fill="x", expand=True)
        ttk.Label(
            heading,
            text="POWER QUALITY ANALYZER",
            style="PqaHeaderTitle.TLabel",
        ).pack(anchor="w")
        ttk.Label(
            heading,
            textvariable=self._metadata,
            style="PqaMeta.TLabel",
        ).pack(anchor="w", pady=(5, 0))

        controls = ttk.Frame(header, style="PqaHeader.TFrame")
        controls.pack(side="right", anchor="e")
        self.status_label = ttk.Label(
            controls,
            textvariable=self._status,
            style="Status.TLabel",
            padding=(10, 5),
        )
        self.status_label.pack(side="left", padx=(0, 12))
        ttk.Button(controls, text="Stop", command=self._on_stop).pack(
            side="left", padx=(0, 8)
        )
        ttk.Button(
            controls,
            text="New Session / Back to Menu",
            command=self._on_new_session,
        ).pack(side="left")

        separator = ttk.Separator(self, orient="horizontal")
        separator.pack(fill="x")
        content = ttk.Frame(self)
        content.pack(fill="both", expand=True)

        navigation = ttk.Frame(content, padding=(12, 14), style="PqaNav.TFrame")
        navigation.pack(side="left", fill="y")
        self._page = ttk.Frame(content, padding=12)
        self._page.pack(side="left", fill="both", expand=True)

        self._active_view: str | None = None
        for view_id, label, view_type in self._VIEW_TYPES:
            view = view_type(self._page)
            view.grid(row=0, column=0, sticky="nsew")
            view.grid_remove()
            self.views[view_id] = view
            ttk.Button(
                navigation,
                text=label,
                command=lambda selected=view_id: self.show_view(selected),
                style="PqaNav.TButton",
                width=22,
            ).pack(fill="x", pady=3)
        ttk.Separator(navigation, orient="horizontal").pack(fill="x", pady=10)
        for label in self._UNAVAILABLE:
            ttk.Button(
                navigation,
                text=f"{label}\n[Unavailable - Phase 2/3]",
                state="disabled",
                style="PqaNav.TButton",
                width=22,
            ).pack(fill="x", pady=3)
        self._page.rowconfigure(0, weight=1)
        self._page.columnconfigure(0, weight=1)
        self.show_view("volts_amps_hertz")

    @staticmethod
    def _metadata_text(metadata: Mapping[str, object]) -> str:
        if "random_seed" in metadata:
            return f"Random seed: {metadata['random_seed']}"
        if "input_file_path" in metadata:
            return f"File: {metadata['input_file_path']}"
        return "Session input metadata unavailable"

    @property
    def status(self) -> str:
        return self._status.get()

    def set_status(self, status: str) -> None:
        self._status.set(status.upper())

    def show_view(self, view_id: str) -> None:
        if view_id not in self.views:
            raise KeyError(f"Unknown measurement view: {view_id}")
        if self._active_view is not None:
            self.views[self._active_view].grid_remove()
        self._active_view = view_id
        self.views[view_id].grid()

    def render(self, batch: AnalysisBatch) -> None:
        for view in self.views.values():
            view.render(batch)