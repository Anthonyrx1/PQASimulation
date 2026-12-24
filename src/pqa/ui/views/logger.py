"""Historical session browser and report-export controls."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from tkinter import filedialog, StringVar, Text, ttk

from pqa.domain.results import (
    AnalysisBatch,
    HistoricalSession,
    QuantityStatistics,
    SessionSummary,
)


_TABLE_LIMIT = 500


def _noop(*_args: object) -> None:
    return None


class LoggerView(ttk.Frame):
    """Render history data delivered by the composition root's worker queue."""

    view_id = "logger"
    title = "Logger / History"
    accepted_analyzers = frozenset()
    quantities = frozenset()

    def __init__(
        self,
        parent: ttk.Misc,
        on_refresh: Callable[[], None] | None = None,
        on_load: Callable[[str], None] | None = None,
        on_export: Callable[[str, str], None] | None = None,
        on_back: Callable[[], None] | None = None,
        active: bool = True,
    ) -> None:
        super().__init__(parent, padding=12)
        self._on_refresh = on_refresh or _noop
        self._on_load = on_load or _noop
        self._on_export = on_export or _noop
        self._on_back = on_back
        self._sessions: dict[str, SessionSummary] = {}
        self._selected_path: str | None = None
        self._loaded_session: HistoricalSession | None = None
        self._load_generation = 0
        self._active = active
        self._status = StringVar(value="Select a session to load its details.")

        header = ttk.Frame(self)
        header.pack(fill="x", pady=(0, 8))
        ttk.Label(header, text=self.title, style="PqaTitle.TLabel").pack(
            side="left", anchor="w", expand=True
        )
        ttk.Button(header, text="Refresh Logs", command=self.refresh).pack(
            side="right", padx=(8, 0)
        )
        self.export_button = ttk.Button(
            header,
            text="Export Report...",
            command=self._choose_export_destination,
            state="disabled",
        )
        self.export_button.pack(side="right")
        if on_back is not None:
            ttk.Button(header, text="Back", command=on_back).pack(
                side="right", padx=(8, 0)
            )

        body = ttk.Panedwindow(self, orient="vertical")
        body.pack(fill="both", expand=True)
        session_frame = ttk.Frame(body, padding=(0, 0, 0, 8))
        details_frame = ttk.Frame(body)
        body.add(session_frame, weight=1)
        body.add(details_frame, weight=3)

        self.session_table = ttk.Treeview(
            session_frame,
            columns=("started", "mode", "session_id", "input"),
            show="headings",
            height=7,
            selectmode="browse",
        )
        for key, label, width in (
            ("started", "Started", 170),
            ("mode", "Input mode", 140),
            ("session_id", "Session ID", 240),
            ("input", "Input / Seed", 320),
        ):
            self.session_table.heading(key, text=label)
            self.session_table.column(key, width=width, anchor="w")
        session_scroll = ttk.Scrollbar(
            session_frame, orient="vertical", command=self.session_table.yview
        )
        self.session_table.configure(yscrollcommand=session_scroll.set)
        self.session_table.pack(side="left", fill="both", expand=True)
        session_scroll.pack(side="right", fill="y")
        self.session_notice = ttk.Label(session_frame, anchor="w")
        self.session_notice.pack(fill="x", pady=(4, 0))
        self.session_table.bind("<<TreeviewSelect>>", self._selection_changed)

        self.details = ttk.Notebook(details_frame)
        self.details.pack(fill="both", expand=True)
        self.metadata_table, self.metadata_notice = self._make_table(
            self.details, "Metadata", (("field", "Field", 190), ("value", "Value", 700))
        )
        self.statistics_table, self.statistics_notice = self._make_table(
            self.details,
            "Statistics",
            (
                ("analyzer", "Analyzer", 120),
                ("quantity", "Quantity", 170),
                ("channel", "Channel", 180),
                ("harmonic", "Harmonic", 85),
                ("frequency", "Frequency (Hz)", 115),
                ("count", "Count", 70),
                ("minimum", "Minimum", 90),
                ("maximum", "Maximum", 90),
                ("mean", "Mean", 90),
                ("total", "Total", 90),
                ("flags", "Flags", 90),
            ),
        )
        self.events_table, self.events_notice = self._make_table(
            self.details,
            "Events",
            (
                ("kind", "Kind", 115),
                ("channels", "Affected channels", 140),
                ("extreme", "Extreme", 90),
                ("reference", "Reference", 90),
                ("start", "Start sample", 105),
                ("end", "End sample", 105),
                ("status", "Status", 105),
                ("flags", "Flags", 90),
            ),
        )
        self.captures_table, self.captures_notice = self._make_table(
            self.details,
            "Captures",
            (
                ("analyzer", "Analyzer", 130),
                ("kind", "Kind", 120),
                ("channel", "Channel", 100),
                ("start", "Start sample", 120),
                ("trigger", "Trigger sample", 120),
                ("rate", "Sample rate (Hz)", 140),
                ("count", "Sample count", 120),
            ),
        )
        self.diagnostics_text = Text(self.details, height=8, wrap="word", state="disabled")
        self.details.add(self.diagnostics_text, text="Diagnostics")
        self.status_label = ttk.Label(self, textvariable=self._status, anchor="w")
        self.status_label.pack(fill="x", pady=(8, 0))

    def _make_table(
        self,
        notebook: ttk.Notebook,
        title: str,
        columns: tuple[tuple[str, str, int], ...],
    ) -> tuple[ttk.Treeview, ttk.Label]:
        frame = ttk.Frame(notebook, padding=8)
        table = ttk.Treeview(
            frame,
            columns=tuple(column[0] for column in columns),
            show="headings",
        )
        for key, label, width in columns:
            table.heading(key, text=label)
            table.column(key, width=width, anchor="w", stretch=True)
        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=table.yview)
        table.configure(yscrollcommand=scrollbar.set)
        table.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        notice = ttk.Label(frame, anchor="w")
        notice.pack(fill="x", pady=(4, 0))
        notebook.add(frame, text=title)
        return table, notice

    @property
    def selected_session_path(self) -> str | None:
        return self._selected_path

    @property
    def load_generation(self) -> int:
        return self._load_generation

    @property
    def is_active(self) -> bool:
        return self._active

    @property
    def loaded_session(self) -> HistoricalSession | None:
        return self._loaded_session

    def set_active(self, active: bool) -> None:
        if self._active != active:
            self._active = active
            if not active:
                self._load_generation += 1
            elif self._selected_path is not None and self._loaded_session is None:
                self._load_generation += 1
                self.show_loading(self._selected_path, self._load_generation)
                self._on_load(self._selected_path)

    def accepts_load(self, session_path: str, generation: int) -> bool:
        return (
            self._active
            and self._selected_path == session_path
            and self._load_generation == generation
        )

    def set_sessions(self, sessions: Sequence[SessionSummary]) -> None:
        self._sessions = {session.session_path: session for session in sessions}
        self._replace_table(
            self.session_table,
            [
                (
                    self._format_time(session.session_start_time),
                    session.input_mode,
                    session.session_id,
                    session.input_file_path
                    or (
                        f"seed {session.random_seed}"
                        if session.random_seed is not None
                        else ""
                    ),
                )
                for session in sessions
            ],
            self.session_notice,
        )
        for item, session in zip(self.session_table.get_children(), sessions):
            self._sessions[item] = session
        if self._selected_path not in {item.session_path for item in sessions}:
            self._selected_path = None
            self._loaded_session = None
            self.export_button.configure(state="disabled")
        self._status.set(f"{len(sessions)} session(s) found.")

    def set_loaded_session(
        self,
        session: HistoricalSession,
        session_path: str | None = None,
        generation: int | None = None,
    ) -> bool:
        selected_path = session_path or session.summary.session_path
        if selected_path != self._selected_path:
            return False
        if generation is not None and not self.accepts_load(selected_path, generation):
            return False
        if not self._active:
            return False
        self._loaded_session = session
        self.export_button.configure(state="normal")
        self._render_session(session)
        self._status.set("Session loaded.")
        return True

    def show_export_confirmation(self, destination: str) -> None:
        self._status.set(f"Report exported: {destination}")

    def show_error(self, message: str, title: str = "Logger / History") -> None:
        self._status.set(f"{title}: {message}")

    def show_loading(self, session_path: str, generation: int) -> None:
        self._selected_path = session_path
        self._load_generation = generation
        self._loaded_session = None
        self.export_button.configure(state="disabled")
        self._clear_details()
        self._status.set("Loading session...")

    def refresh(self) -> None:
        self._status.set("Refreshing logs...")
        self._on_refresh()

    def render(self, batch: AnalysisBatch) -> None:
        _ = batch
        return None

    @staticmethod
    def _format_time(value: float | str | None) -> str:
        return "" if value is None else str(value)

    def _selection_changed(self, _event: object) -> None:
        _ = _event
        selection = self.session_table.selection()
        if not selection:
            return
        session = self._sessions.get(selection[0])
        if session is None:
            return
        if (
            self._selected_path == session.session_path
            and (
                self._loaded_session is not None
                or self._status.get() == "Loading session..."
            )
        ):
            return
        self._load_generation += 1
        self.show_loading(session.session_path, self._load_generation)
        self._on_load(session.session_path)

    def _choose_export_destination(self) -> None:
        if self._loaded_session is None or self._selected_path is None:
            return
        destination = filedialog.asksaveasfilename(
            parent=self,
            title="Export session report",
            defaultextension=".md",
            filetypes=(("Markdown report", "*.md"), ("CSV report", "*.csv")),
        )
        if destination:
            self._on_export(self._selected_path, destination)

    def _render_session(self, session: HistoricalSession) -> None:
        summary = session.summary
        metadata = (
            ("Session ID", summary.session_id),
            ("Started", self._format_time(summary.session_start_time)),
            ("Input mode", summary.input_mode),
            ("Input file", summary.input_file_path or ""),
            ("Random seed", "" if summary.random_seed is None else summary.random_seed),
            ("Sample rate (Hz)", "" if summary.sample_rate is None else summary.sample_rate),
            ("Session path", summary.session_path),
            ("Record count", session.record_count),
            ("Event count", session.event_count),
            ("Capture count", session.capture_count),
            ("Dropped records", session.dropped_records),
        )
        self._replace_table(self.metadata_table, list(metadata), self.metadata_notice)
        self._replace_table(
            self.statistics_table,
            [
                (
                    item.analyzer.value,
                    item.quantity.value,
                    self._system_channel_label(item),
                    "" if item.harmonic_order is None else item.harmonic_order,
                    "" if item.frequency_hz is None else item.frequency_hz,
                    item.count,
                    item.minimum,
                    item.maximum,
                    item.mean,
                    item.total,
                    int(item.flags),
                )
                for item in session.statistics
            ],
            self.statistics_notice,
        )
        self._replace_table(
            self.events_table,
            [
                (
                    event.kind.value,
                    ", ".join(channel.value for channel in event.affected_channels),
                    event.extreme_value,
                    event.reference_value,
                    event.start_sample_index,
                    "" if event.end_sample_index is None else event.end_sample_index,
                    event.status.value,
                    int(event.flags),
                )
                for event in session.events
            ],
            self.events_notice,
        )
        self._replace_table(
            self.captures_table,
            [
                (
                    capture.analyzer.value,
                    capture.kind.value,
                    capture.channel.value,
                    capture.start_sample_index,
                    capture.trigger_sample_index,
                    capture.sample_rate,
                    capture.sample_count,
                )
                for capture in session.captures
            ],
            self.captures_notice,
        )
        diagnostics = list(session.diagnostics)
        if session.dropped_records:
            diagnostics.append(f"Warning: {session.dropped_records} dropped records")
        if not diagnostics:
            diagnostics.append("No diagnostics.")
        self.diagnostics_text.configure(state="normal")
        self.diagnostics_text.delete("1.0", "end")
        self.diagnostics_text.insert("1.0", "\n".join(diagnostics[:_TABLE_LIMIT]))
        if len(diagnostics) > _TABLE_LIMIT:
            self.diagnostics_text.insert(
                "end",
                f"\nShowing first {_TABLE_LIMIT} of {len(diagnostics)} diagnostics.",
            )
        self.diagnostics_text.configure(state="disabled")

    @staticmethod
    def _system_channel_label(statistic: QuantityStatistics) -> str:
        if (
            statistic.channel.value == "L1"
            and statistic.analyzer.value in {"UNBALANCE", "POWER_ENERGY"}
        ):
            return "Three-phase/system aggregate (L1)"
        return statistic.channel.value

    @staticmethod
    def _replace_table(
        table: ttk.Treeview,
        rows: Sequence[Sequence[object]],
        notice: ttk.Label | None,
    ) -> None:
        children = table.get_children()
        if children:
            table.delete(*children)
        for row in rows[:_TABLE_LIMIT]:
            table.insert("", "end", values=tuple(row))
        if notice is not None:
            if len(rows) > _TABLE_LIMIT:
                notice.configure(
                    text=f"Showing first {_TABLE_LIMIT} of {len(rows)} rows."
                )
            else:
                notice.configure(text="")

    def _clear_details(self) -> None:
        for table in (
            self.metadata_table,
            self.statistics_table,
            self.events_table,
            self.captures_table,
        ):
            self._replace_table(table, (), None)
        self.diagnostics_text.configure(state="normal")
        self.diagnostics_text.delete("1.0", "end")
        self.diagnostics_text.configure(state="disabled")