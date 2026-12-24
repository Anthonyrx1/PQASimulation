"""Main PQA dashboard with dropdown-driven analyzer navigation."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from tkinter import Menu, StringVar, ttk
from typing import Any

from pqa.domain.results import AnalysisBatch
from pqa.domain.settings import PQASettings
from pqa.ui.setup_view import SetupView
from pqa.ui.view import MeasurementView
from pqa.ui.views.dips_swells import DipsSwellsView
from pqa.ui.views.flicker import FlickerView
from pqa.ui.views.harmonics import HarmonicsView
from pqa.ui.views.power_energy import PowerEnergyView
from pqa.ui.views.unbalance import UnbalanceView
from pqa.ui.views.volts_amps_hertz import VoltsAmpsHertzView
from pqa.ui.views.transients import TransientsView
from pqa.ui.views.inrush import InrushView
from pqa.ui.views.mains_signaling import MainsSignalingView
from pqa.ui.views.logger import LoggerView


@dataclass(frozen=True, slots=True)
class ViewRegistration:
    mode_id: str
    title: str
    feature_name: str
    view_class: type


VIEW_REGISTRY = (
    ViewRegistration(
        "volts_amps_hertz",
        "Volts / Amps / Hertz",
        "VOLTS_AMPS_HERTZ",
        VoltsAmpsHertzView,
    ),
    ViewRegistration("dips_swells", "Dips & Swells", "VOLTAGE_EVENTS", DipsSwellsView),
    ViewRegistration("harmonics", "Harmonics", "HARMONICS", HarmonicsView),
    ViewRegistration("unbalance", "Unbalance", "UNBALANCE", UnbalanceView),
    ViewRegistration("power_energy", "Power & Energy", "POWER_ENERGY", PowerEnergyView),
    ViewRegistration("transients", "Transients", "TRANSIENTS", TransientsView),
    ViewRegistration("inrush", "Inrush", "INRUSH", InrushView),
    ViewRegistration(
        "mains_signaling",
        "Mains Signaling",
        "MAINS_SIGNALING",
        MainsSignalingView,
    ),
    ViewRegistration(
        "logger",
        "Logger / History",
        "LOGGER_HISTORY",
        LoggerView,
    ),
)


class Dashboard(ttk.Frame):
    """PQA shell displaying session status, metadata, and measurement views."""

    def __init__(
        self,
        parent: ttk.Misc,
        metadata: Mapping[str, object],
        on_stop: Callable[[], None],
        on_new_session: Callable[[], None],
        settings: PQASettings | None = None,
        on_exit: Callable[[], None] | None = None,
        on_history_refresh: Callable[[], None] | None = None,
        on_history_load: Callable[[str], None] | None = None,
        on_history_export: Callable[[str, str], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_stop = on_stop
        self._on_new_session = on_new_session
        self._on_exit = on_exit
        self.settings = settings
        self._status = StringVar(value="RUNNING")
        self._metadata = StringVar(value=self._metadata_text(metadata))
        self._mode_titles: tuple[str, ...] = ()
        self._title_to_registration: dict[str, ViewRegistration] = {}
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
        ttk.Label(controls, text="Mode:", style="PqaMeta.TLabel").pack(
            side="left", padx=(0, 6)
        )
        enabled = (
            set(settings.features.enabled_analyzers)
            if settings is not None
            else {registration.feature_name for registration in VIEW_REGISTRY}
        )
        active = tuple(
            registration
            for registration in VIEW_REGISTRY
            if registration.mode_id == "logger" or registration.feature_name in enabled
        )
        self._mode_titles = tuple(registration.title for registration in active)
        self._title_to_registration = {
            registration.title: registration
            for registration in active
        }
        self._mode = StringVar()
        self.mode_selector = ttk.Combobox(
            controls,
            textvariable=self._mode,
            values=self._mode_titles,
            state="readonly",
            width=23,
        )
        self.mode_selector.pack(side="left", padx=(0, 12))
        self.mode_selector.bind("<<ComboboxSelected>>", self._mode_selected)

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

        ttk.Separator(self, orient="horizontal").pack(fill="x")
        self._page = ttk.Frame(self, padding=12)
        self._page.pack(fill="both", expand=True)
        self._page.rowconfigure(0, weight=1)
        self._page.columnconfigure(0, weight=1)
        self._active_view: str | None = None
        self._setup_view: SetupView | None = None

        for registration in active:
            if registration.mode_id == "logger":
                view = registration.view_class(
                    self._page,
                    on_refresh=on_history_refresh,
                    on_load=on_history_load,
                    on_export=on_history_export,
                    active=False,
                )
            elif registration.mode_id == "harmonics" and settings is not None:
                view = registration.view_class(
                    self._page,
                    h_max=settings.features.h_max,
                )
            else:
                view = registration.view_class(self._page)
            view.grid(row=0, column=0, sticky="nsew")
            view.grid_remove()
            self.views[registration.mode_id] = view

        if active:
            self._mode.set(active[0].title)
            self.show_view(active[0].mode_id)
        self._create_application_menu(parent.winfo_toplevel())

    @staticmethod
    def _metadata_text(metadata: Mapping[str, object]) -> str:
        if "random_seed" in metadata:
            return f"Random seed: {metadata['random_seed']}"
        if "input_file_path" in metadata:
            return f"File: {metadata['input_file_path']}"
        return "Session input metadata unavailable"

    def _create_application_menu(self, root: Any) -> None:
        menu_bar = Menu(root)
        root.config(menu=menu_bar)

        session_menu = Menu(menu_bar, tearoff=False)
        self.session_menu = session_menu
        session_menu.add_command(
            label="New Session / Back to Menu",
            command=self._on_new_session,
        )
        session_menu.add_command(
            label="Logger / History",
            command=lambda: self.show_view("logger"),
        )
        session_menu.add_command(label="Stop Session", command=self._on_stop)
        session_menu.add_separator()
        session_menu.add_command(
            label="Exit",
            command=(self._on_exit if self._on_exit is not None else root.quit),
        )
        menu_bar.add_cascade(label="Session", menu=session_menu)

        measure_menu = Menu(menu_bar, tearoff=False)
        self.measure_menu = measure_menu
        self._measure_indices: dict[str, int] = {}
        for index, title in enumerate(self._mode_titles):
            registration = self._title_to_registration[title]
            measure_menu.add_radiobutton(
                label=title,
                value=title,
                variable=self._mode,
                command=lambda mode=registration.mode_id: self.show_view(mode),
            )
            self._measure_indices[registration.mode_id] = index
        measure_menu.add_separator()
        for label in ("Flicker [Unavailable]",):
            measure_menu.add_command(label=label, state="disabled")
        menu_bar.add_cascade(label="Measure", menu=measure_menu)

        setup_menu = Menu(menu_bar, tearoff=False)
        setup_menu.add_command(
            label="Active Configuration & Thresholds",
            command=self.show_setup,
        )
        menu_bar.add_cascade(label="Setup", menu=setup_menu)

    def _mode_selected(self, _event: object) -> None:
        registration = self._title_to_registration.get(self._mode.get())
        if registration is not None:
            self.show_view(registration.mode_id)

    def show_view(self, view_id: str) -> None:
        if view_id not in self.views:
            return
        if self._active_view == "logger":
            logger_view = self.views.get("logger")
            if isinstance(logger_view, LoggerView):
                logger_view.set_active(False)
        if self._setup_view is not None:
            self._setup_view.grid_remove()
        if self._active_view is not None:
            self.views[self._active_view].grid_remove()
        self._active_view = view_id
        self.views[view_id].grid()
        if view_id == "logger":
            logger_view = self.views.get("logger")
            if isinstance(logger_view, LoggerView):
                logger_view.set_active(True)
        for title, registration in self._title_to_registration.items():
            if registration.mode_id == view_id:
                self._mode.set(title)
                break

    def show_setup(self) -> None:
        if self.settings is None:
            return
        if self._active_view == "logger":
            logger_view = self.views.get("logger")
            if isinstance(logger_view, LoggerView):
                logger_view.set_active(False)
        if self._active_view is not None:
            self.views[self._active_view].grid_remove()
        if self._setup_view is None:
            self._setup_view = SetupView(self._page, self.settings)
            self._setup_view.grid(row=0, column=0, sticky="nsew")
        else:
            self._setup_view.grid()

    @property
    def status(self) -> str:
        return self._status.get()

    def set_status(self, status: str) -> None:
        self._status.set(status.upper())

    def render(self, batch: AnalysisBatch) -> None:
        for view in self.views.values():
            view.render(batch)
